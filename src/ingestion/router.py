import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from .connectors import CONNECTORS, GATE_LOG, INGEST_LOG, load_candidates, read_jsonl
from .schema import Schemas


TOKENS = {
    "PII_EMAIL": "<EMAIL>", "PII_PHONE": "<PHONE>", "PII_AADHAAR": "<AADHAAR>", "PII_PAN": "<PAN>",
}
FIELD_PATH = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*(?:\.[a-zA-Z_][a-zA-Z_0-9]*|\[\d+\])*")
GATE_ORDER = ("schema", "version_freshness", "consistency", "feed_presence", "pii")


def mask_reported_fields(record, report):
    """C6 reports paths and reason codes. Redact the full field without re-detecting PII."""
    for gate in report["gate_results"]:
        if gate["gate"] != "pii" or gate["status"] != "masked_and_flagged":
            continue
        tokens = list(dict.fromkeys(TOKENS[code] for code in gate["reason_codes"]))
        if not tokens or not gate["masked_fields"]:
            raise ValueError("Incomplete C6 masking decision")
        for path in gate["masked_fields"]:
            if not FIELD_PATH.fullmatch(path):
                raise ValueError("Invalid C6 masked field path")
            parts = [int(part) if part.isdigit() else part for part in re.findall(r"\w+", path)]
            parent = record
            for part in parts[:-1]:
                parent = parent[part]
            if not isinstance(parent[parts[-1]], str) or parts[0] == "provenance":
                raise ValueError("Invalid C6 masking target")
            parent[parts[-1]] = " ".join(tokens)


def _json_date(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _approved(decision):
    gates = decision["gate_results"]
    return (
        decision["final"] == "pass"
        and tuple(gate["gate"] for gate in gates) == GATE_ORDER
        and all(gate["status"] == "pass" for gate in gates[:-1])
        and gates[-1]["status"] in ("pass", "masked_and_flagged")
    )


def _reconciliation_valid(record, profile):
    if not profile or record["employee_id"] != profile["employee_id"]:
        return False
    reconciliation = record["reconciliation"]
    match = reconciliation["matched_jd_responsibility"]
    if reconciliation["status"] == "reconciled":
        return reconciliation["maps_to_jd"] and match in profile["jd"]["responsibilities"]
    return not reconciliation["maps_to_jd"] and match is None


def write_parquet(path, rows, schema=None):
    import pyarrow as pa
    import pyarrow.parquet as pq

    table = pa.Table.from_pylist(rows, schema=schema)
    _atomic_write(path, lambda temporary: pq.write_table(table, temporary, compression="snappy"))


def _atomic_write(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        write(temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def route(root):
    """Project Bronze records into Silver using C6 decisions. The quality stage owns quarantine."""
    root = Path(root)
    silver = root / "data/silver"
    decisions = {}
    for row in read_jsonl(root / GATE_LOG):
        key = row["source"], row["record_id"]
        if key not in decisions or _json_date(row["evaluated_at"]) >= _json_date(decisions[key]["evaluated_at"]):
            decisions[key] = row

    hashes_per_second = defaultdict(set)
    for row in read_jsonl(root / INGEST_LOG):
        hashes_per_second[row["source"], row["ingested_at"]].add(row["sha256"])

    schemas = Schemas()
    projections = {}
    profiles = {}
    eligible = defaultdict(list)
    counts = {"pass": 0, "quarantine": 0, "pending": 0}
    keys = set()
    for receipt, record in load_candidates(root):
        category = receipt["connector"]
        id_field = {
            "profiles": "case_id", "schedule": "employee_id", "adhoc": "doc_id",
            "catalogue": "module_id" if "module_id" in record else "rubric_id",
        }[category]
        identifier = record[id_field]
        key = category, identifier
        if key in keys:
            raise ValueError(f"Duplicate {category} record ID: {identifier}")
        keys.add(key)
        decision = decisions.get((receipt["source"], identifier))
        if decision:
            evaluated = _json_date(decision["evaluated_at"])
            ingested = _json_date(receipt["ingested_at"])
            ambiguous = len(hashes_per_second[receipt["source"], receipt["ingested_at"]]) > 1
            if evaluated < ingested or (ambiguous and evaluated == ingested):
                counts["pending"] += 1
                continue
            if decision["final"] == "quarantine":
                counts["quarantine"] += 1
                continue
            if not _approved(decision):
                counts["pending"] += 1
                continue
            original_id = identifier
            mask_reported_fields(record, decision)
            if record[id_field] != original_id:
                raise ValueError("C6 attempted to mask a record identifier")
        elif category in ("profiles", "adhoc"):
            counts["pending"] += 1
            continue
        schema, _ = CONNECTORS[category].source_schema(receipt["source"])
        schemas.validate(schema, record)
        if category == "profiles":
            profiles[identifier] = record
        eligible[category].append((identifier, schema, record))

    employees = {profile["employee_id"] for profile in profiles.values()}
    for category, entries in eligible.items():
        for identifier, schema, record in entries:
            if category == "adhoc" and not _reconciliation_valid(record, profiles.get(record["case_id"])):
                counts["pending"] += 1
                continue
            if category == "schedule" and identifier not in employees:
                counts["pending"] += 1
                continue
            counts["pass"] += 1
            if category == "adhoc":
                path = silver / category / f"{identifier}.json"
            elif category == "catalogue":
                path = silver / category / ("modules.parquet" if schema == "module" else "rubrics.parquet")
            else:
                path = silver / category / f"{identifier}.parquet"
            projections.setdefault(path, (schema, []))[1].append(record)

    for category, extension in (("profiles", "parquet"), ("catalogue", "parquet"),
                                ("schedule", "parquet"), ("adhoc", "json")):
        for path in (silver / category).glob(f"*.{extension}"):
            if path not in projections:
                path.unlink()
    for path, (schema, records) in projections.items():
        if path.suffix == ".json":
            body = json.dumps(records[0], ensure_ascii=False, indent=2) + "\n"
            _atomic_write(path, lambda temporary: temporary.write_text(body, encoding="utf-8", newline="\n"))
        else:
            omitted = ()
            if schema == "profile" and "current_role_jd" not in records[0]["evidence"]:
                omitted = (("evidence", "current_role_jd"),)
            write_parquet(path, records, schemas.arrow_schema(schema, omitted))
    return counts
