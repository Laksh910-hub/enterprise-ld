import json
import shutil
from collections import Counter
from pathlib import Path
from tempfile import mkdtemp

from .connectors import GATE_LOG, INGEST_LOG, append_jsonl, ingest, load_candidates, read_jsonl, utc_timestamp
from .router import route, write_parquet
from .storage.olap import build_olap, run_queries
from .storage.vector import build_vector_store


FIXTURES = Path(__file__).with_name("demo_fixtures")


def write_mock_gate_results(root):
    malformed = json.loads((FIXTURES / "case-4-c6.json").read_text(encoding="utf-8"))
    evaluated_at = utc_timestamp()
    for receipt, record in load_candidates(root):
        if receipt["connector"] not in ("profiles", "adhoc"):
            continue
        identifier = record.get("case_id") if receipt["connector"] == "profiles" else record["doc_id"]
        if identifier == malformed["record_id"]:
            result = {**malformed, "evaluated_at": evaluated_at}
        else:
            result = {
                "record_id": identifier, "source": receipt["source"], "evaluated_at": evaluated_at,
                "gate_results": [
                    {"gate": gate["gate"], "status": "pass", "reason_codes": []}
                    for gate in malformed["gate_results"]
                ],
                "final": "pass",
            }
        append_jsonl(root / GATE_LOG, result)


def seed_demo_features(root):
    feature = json.loads((FIXTURES / "case-1-c7.json").read_text(encoding="utf-8"))
    write_parquet(root / "data/silver/features" / f"{feature['case_id']}.parquet", [feature])


def run_demo(root=None):
    project = Path(__file__).resolve().parents[2]
    if root is None:
        runs = project / "outputs/runs"
        runs.mkdir(parents=True, exist_ok=True)
        root = Path(mkdtemp(prefix="owner-a-smoke-", dir=runs))
        log = project / "outputs/logs" / f"{root.name}.txt"
    else:
        root = Path(root)
        if root.exists() and any(root.iterdir()):
            raise ValueError("Choose an empty --root for the Owner A smoke test")
        log = root / "smoke-log.txt"

    lines = ["Owner A smoke test (synthetic fixtures)", f"Run workspace: {root}"]
    shutil.copytree(project / "data/raw", root / "data/raw")
    receipts = ingest(root)
    lines.append(f"Ingestion: {dict(Counter(row['status'] for row in receipts))}")
    write_mock_gate_results(root)
    lines.append(f"Routing (mock C6 decisions): {route(root)}")
    seed_demo_features(root)
    lines.append("DuckDB (C7 fixture in features):")
    for query, rows in run_queries(build_olap(root)).items():
        lines.append(f"  {query}: {json.dumps(rows)}")
    lines.append(f"ChromaDB: {build_vector_store(root)}")
    lines.append("Ingest audit tail:")
    for row in read_jsonl(root / INGEST_LOG)[-3:]:
        lines.append(json.dumps(row))
    log.parent.mkdir(parents=True, exist_ok=True)
    output = "\n".join(lines)
    log.write_text(output + "\n", encoding="utf-8", newline="\n")
    print(output)
