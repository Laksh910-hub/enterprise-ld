import hashlib
import json
from pathlib import Path

from ..schema import Schemas
from .adhoc import ADHOC
from .base import GATE_LOG, INGEST_LOG, append_jsonl, read_jsonl, utc_timestamp
from .catalogue import CATALOGUE
from .profiles import PROFILES
from .schedule import SCHEDULE


CONNECTORS = {connector.category: connector for connector in (PROFILES, CATALOGUE, SCHEDULE, ADHOC)}


def ingest(root):
    root = Path(root)
    schemas = Schemas()
    previous_sources = {Path(row["source"]) for row in read_jsonl(root / INGEST_LOG)}
    return [row for connector in CONNECTORS.values() for row in connector.run(root, schemas, previous_sources)]


def load_candidates(root):
    """Read the latest successful Bronze snapshot per source, paired with its C16 receipt."""
    root = Path(root)
    latest = {}
    for row in read_jsonl(root / INGEST_LOG):
        latest[row["source"]] = row
    schemas = Schemas()
    for row in latest.values():
        if row["status"] != "ingested":
            continue
        bronze = (root / row["bronze_path"]).read_bytes()
        if hashlib.sha256(bronze).hexdigest() != row["sha256"]:
            raise ValueError(f"Bronze checksum mismatch: {row['bronze_path']}")
        for record in CONNECTORS[row["connector"]].records(json.loads(bronze), row["source"], schemas):
            yield row, {
                **record,
                "provenance": {
                    "source_file": row["source"], "ingested_at": row["ingested_at"],
                    "source_sha256": row["sha256"],
                },
            }
