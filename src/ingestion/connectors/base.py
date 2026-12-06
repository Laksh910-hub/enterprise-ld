import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import sleep

from jsonschema import ValidationError

from ..schema import Schemas


AUDIT = Path("data/bronze/audit")
INGEST_LOG = AUDIT / "ingest_log.jsonl"
GATE_LOG = AUDIT / "gate_results.jsonl"


def utc_timestamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def append_jsonl(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_jsonl(path):
    try:
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except FileNotFoundError:
        return []


def read_with_retry(path):
    for attempt in range(1, 4):
        try:
            return path.read_bytes(), attempt, "ingested"
        except OSError as error:
            status = "source_missing" if isinstance(error, FileNotFoundError) else "read_error"
            if attempt == 3:
                return None, attempt, status
            sleep(0.05 * 2 ** (attempt - 1))


@dataclass(frozen=True)
class IngestConnector:
    category: str
    sources: dict
    extra_schema: str | None = None

    def source_schema(self, source):
        return self.sources.get(Path(source).name, (self.extra_schema, False))

    def records(self, payload, source, schemas):
        schema, collection = self.source_schema(source)
        if collection and not isinstance(payload, list):
            raise ValidationError("Expected a JSON array of records")
        records = payload if collection else [payload]
        if not records:
            raise ValidationError("Expected at least one record")
        for record in records:
            schemas.validate(schema, record)
        return records

    def run(self, root, schemas, previous_sources):
        directory = Path("data/raw") / self.category
        sources = {directory / name for name in self.sources}
        if self.extra_schema:
            sources.update(path.relative_to(root) for path in (root / directory).glob("*.json"))
            sources.update(path for path in previous_sources if path.parent == directory)
        return [self.ingest(root, source, schemas) for source in sorted(sources)]

    def ingest(self, root, source, schemas):
        raw, attempts, status = read_with_retry(root / source)
        checksum = hashlib.sha256(raw).hexdigest() if raw is not None else None
        bronze = None
        if raw is not None:
            try:
                self.records(json.loads(raw), source, schemas)
            except (UnicodeError, ValueError, ValidationError):
                status = "invalid_structure"
            else:
                bronze = self.write_bronze(root, source, raw, checksum)
        row = {
            "connector": self.category,
            "source": source.as_posix(),
            "bronze_path": bronze.as_posix() if bronze else None,
            "sha256": checksum,
            "ingested_at": utc_timestamp(),
            "status": status,
            "attempts": attempts,
        }
        append_jsonl(root / INGEST_LOG, row)
        return row

    def write_bronze(self, root, source, raw, checksum):
        directory = Path("data/bronze") / self.category
        (root / directory).mkdir(parents=True, exist_ok=True)
        while True:
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            path = directory / f"{source.stem}__{timestamp}__{checksum[:8]}.json"
            try:
                handle = (root / path).open("xb")
            except FileExistsError:
                continue
            with handle:
                handle.write(raw)
            return path

