import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import chromadb
import numpy as np
import pyarrow.parquet as pq
from chromadb.api.types import EmbeddingFunction
from chromadb.config import Settings
from chromadb.utils.embedding_functions import register_embedding_function


@register_embedding_function
class SkillTextEmbedding(EmbeddingFunction):
    """Versioned local bag-of-words vectors for the controlled vocabulary and short notes."""

    def __init__(self, dimension=4096):
        self.dimension = dimension

    @staticmethod
    def name():
        return "aas_skill_text_v1"

    def get_config(self):
        return {"dimension": self.dimension}

    @staticmethod
    def build_from_config(config):
        return SkillTextEmbedding(**config)

    def default_space(self):
        return "cosine"

    def __call__(self, input):
        vectors = []
        for text in input:
            counts = Counter(re.findall(r"[a-z0-9_]+", text.lower()))
            vector = np.zeros(self.dimension, dtype=np.float32)
            for token, count in counts.items():
                key = hashlib.sha256(token.encode()).digest()
                index = int.from_bytes(key[:4], "big") % self.dimension
                vector[index] += np.log1p(count)
            norm = np.linalg.norm(vector)
            vectors.append(vector / norm if norm else vector)
        return vectors


def open_store(root):
    return chromadb.PersistentClient(
        path=str(Path(root).resolve() / "storage/chroma"),
        settings=Settings(anonymized_telemetry=False),
    )


def _read_rows(path):
    if path.exists():
        return pq.read_table(path).to_pylist()
    return []


def build_vector_store(root):
    root = Path(root)
    silver = root / "data/silver"
    entries = {"jd_documents": [], "module_catalogue": [], "rubric_templates": [], "poc_guides": []}
    guides_by_case = {}
    for path in sorted((silver / "profiles").glob("*.parquet")):
        for profile in _read_rows(path):
            case_id = profile["case_id"]
            jds = [("assigned", profile["jd"])]
            if "current_role_jd" in profile["evidence"]:
                jds.append(("current", profile["evidence"]["current_role_jd"]))
            for role, jd in jds:
                if jd["jd_version"]:
                    skills = [item["skill"] for item in jd["required_skills"]]
                    text = "\n".join([jd["role_title"], *jd["responsibilities"], "Skills: " + ", ".join(skills)])
                    entries["jd_documents"].append((
                        f"{case_id}:{role}", text,
                        {"case_id": case_id, "jd_version": jd["jd_version"], **profile["provenance"]},
                    ))
            if brief := profile["evidence"]["poc_brief"]:
                guides_by_case[case_id] = (brief, profile["employee_id"])

    for module in _read_rows(silver / "catalogue/modules.parquet"):
        skills = [item["skill"] for item in module["skills"]]
        outcomes = ", ".join(f"{item['skill']} gain {item['level_gain']}" for item in module["skills"])
        text = f"{module['title']}\nSkills: {outcomes}. {module['modality']}; {module['duration_hours']:g} hours."
        entries["module_catalogue"].append((
            module["module_id"], text,
            {"module_id": module["module_id"], "skills": skills, **module["provenance"]},
        ))
    for rubric in _read_rows(silver / "catalogue/rubrics.parquet"):
        text = json.dumps({key: value for key, value in rubric.items() if key != "provenance"})
        entries["rubric_templates"].append((
            rubric["rubric_id"], text,
            {"rubric_id": rubric["rubric_id"], "reviewer_role": rubric["reviewer_role"], **rubric["provenance"]},
        ))
    for path in sorted((silver / "adhoc").glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc["case_id"] in guides_by_case:
            brief, employee_id = guides_by_case[doc["case_id"]]
            entries["poc_guides"].append((
                doc["doc_id"], f"{brief['title']}\n{doc['content']}",
                {"doc_id": doc["doc_id"], "case_id": doc["case_id"],
                 "employee_id": employee_id, **doc["provenance"]},
            ))

    client = open_store(root)
    counts = {}
    for name, documents in entries.items():
        collection = client.get_or_create_collection(name, embedding_function=SkillTextEmbedding())
        stale_ids = set(collection.get(include=[])["ids"]) - {row[0] for row in documents}
        if stale_ids:
            collection.delete(ids=sorted(stale_ids))
        if documents:
            ids, texts, metadata = zip(*documents)
            collection.upsert(ids=list(ids), documents=list(texts), metadatas=list(metadata))
        counts[name] = collection.count()
    return counts
