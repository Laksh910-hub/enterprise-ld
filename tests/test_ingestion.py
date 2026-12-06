import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pyarrow.parquet as pq

from src.ingestion.connectors import (
    CONNECTORS, GATE_LOG, INGEST_LOG, append_jsonl, ingest, read_jsonl, utc_timestamp,
)
from src.ingestion.demo import write_mock_gate_results
from src.ingestion.router import route
from src.ingestion.schema import Schemas


CASE_ONE = Path("data/raw/profiles/case-1.json")
SILVER_CASE_ONE = Path("data/silver/profiles/case-1-onboarding.parquet")


def test_bronze_immutable_naming(owner_a_root):
    root = owner_a_root
    connector = CONNECTORS["profiles"]
    original = (root / CASE_ONE).read_bytes()
    first = connector.ingest(root, CASE_ONE, Schemas())
    second = connector.ingest(root, CASE_ONE, Schemas())
    checksum = hashlib.sha256(original).hexdigest()
    assert first["bronze_path"] != second["bronze_path"]
    for row in first, second:
        assert row["sha256"] == checksum
        assert re.fullmatch(rf"case-1__\d{{8}}T\d{{12}}Z__{checksum[:8]}\.json", Path(row["bronze_path"]).name)
        assert (root / row["bronze_path"]).read_bytes() == original


def test_ingest_log_appended(owner_a_root):
    root = owner_a_root
    first = ingest(root)
    second = ingest(root)
    assert len(first) == len(second) == 10
    audit = read_jsonl(root / INGEST_LOG)
    assert audit == first + second
    for row in audit:
        assert set(row) == {"connector", "source", "bronze_path", "sha256", "ingested_at", "status", "attempts"}
        assert row["status"] == "ingested"
        assert row["attempts"] == 1


def test_retry_on_transient_failure(owner_a_root, monkeypatch):
    root = owner_a_root
    original = Path.read_bytes
    transient_attempts = []

    def intermittent(path):
        if path == root / CASE_ONE:
            transient_attempts.append(path)
            if len(transient_attempts) < 3:
                raise FileNotFoundError(path)
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", intermittent)
    (root / "data/raw/profiles/case-2.json").unlink()
    rows = {row["source"]: row for row in ingest(root)}
    assert rows[CASE_ONE.as_posix()]["attempts"] == len(transient_attempts) == 3
    assert rows[CASE_ONE.as_posix()]["status"] == "ingested"
    missing = rows["data/raw/profiles/case-2.json"]
    assert missing["attempts"] == 3
    assert missing["status"] == "source_missing"
    assert missing["bronze_path"] is None
    assert rows["data/raw/profiles/case-3.json"]["status"] == "ingested"


def test_silver_matches_contract(owner_a_root):
    root = owner_a_root
    fixture = Path(__file__).parent / "fixtures/owner_a/case-1-c1.json"
    profile = json.loads(fixture.read_text(encoding="utf-8"))
    raw_profile = {key: value for key, value in profile.items() if key != "provenance"}
    (root / CASE_ONE).write_text(json.dumps(raw_profile), encoding="utf-8")
    rows = ingest(root)
    receipt = next(row for row in rows if row["source"] == CASE_ONE.as_posix())
    write_mock_gate_results(root)
    route(root)
    profile["provenance"]["ingested_at"] = receipt["ingested_at"]
    profile["provenance"]["source_sha256"] = receipt["sha256"]
    assert pq.read_table(root / SILVER_CASE_ONE).to_pylist() == [profile]


def test_quarantined_never_silver(owner_a_root):
    root = owner_a_root
    rows = ingest(root)
    assert next(row for row in rows if row["source"].endswith("case-4.json"))["status"] == "ingested"
    write_mock_gate_results(root)
    route(root)
    assert len(list((root / "data/silver/profiles").glob("*.parquet"))) == 3
    assert not (root / "data/silver/profiles/case-4-malformed.parquet").exists()
    assert not (root / "data/silver/schedule/E-4044.parquet").exists()


def test_masked_pass_projects_only_masked_text_and_later_quarantine_removes_silver(owner_a_root):
    root = owner_a_root
    original = json.loads((root / CASE_ONE).read_text(encoding="utf-8"))
    original["evidence"]["interview_feedback"]["positives"][0] += " reviewer@example.com"
    (root / CASE_ONE).write_text(json.dumps(original), encoding="utf-8")
    ingest(root)
    before = route(root)
    assert before["pending"] == 10
    assert not (root / SILVER_CASE_ONE).exists()
    write_mock_gate_results(root)
    decision = next(row for row in read_jsonl(root / GATE_LOG) if row["record_id"] == original["case_id"])
    decision["gate_results"][-1].update(
        status="masked_and_flagged", reason_codes=["PII_EMAIL"],
        masked_fields=["evidence.interview_feedback.positives[0]"],
    )
    decision["evaluated_at"] = utc_timestamp()
    append_jsonl(root / GATE_LOG, decision)
    route(root)
    profile = pq.read_table(root / SILVER_CASE_ONE).to_pylist()[0]
    assert profile["evidence"]["interview_feedback"]["positives"] == ["<EMAIL>", "clear communication"]
    decision["final"] = "quarantine"
    append_jsonl(root / GATE_LOG, decision)
    route(root)
    assert not (root / SILVER_CASE_ONE).exists()
    assert not (root / "data/silver/adhoc/DOC-KT-0007.json").exists()


def test_changed_bronze_requires_fresh_gate_result(owner_a_root, monkeypatch):
    root = owner_a_root
    timestamp = utc_timestamp()
    monkeypatch.setattr("src.ingestion.connectors.base.utc_timestamp", lambda: timestamp)
    monkeypatch.setattr("src.ingestion.demo.utc_timestamp", lambda: timestamp)
    ingest(root)
    write_mock_gate_results(root)
    route(root)
    assert (root / SILVER_CASE_ONE).exists()

    source = root / CASE_ONE
    profile = json.loads(source.read_text(encoding="utf-8"))
    profile["evidence"]["interview_feedback"]["positives"].append("New interview note")
    source.write_text(json.dumps(profile), encoding="utf-8")
    CONNECTORS["profiles"].ingest(root, CASE_ONE, Schemas())
    route(root)
    assert not (root / SILVER_CASE_ONE).exists()


def test_case_one_inputs_and_reference_data(owner_a_root):
    raw = owner_a_root / "data/raw"
    profile = json.loads((owner_a_root / CASE_ONE).read_text(encoding="utf-8"))
    evidence = {row["skill"]: row["level"] for row in profile["evidence"]["resume_skills"]}
    gaps = {
        row["skill"]: row["min_level"] - evidence.get(row["skill"], 0)
        for row in profile["jd"]["required_skills"] if row["min_level"] > evidence.get(row["skill"], 0)
    }
    assert gaps == {"sql": 1, "dbt": 2, "dashboarding": 2}
    unmapped = [note["severity"] for note in profile["evidence"]["week1_unsaid"] if not note["maps_to_jd"]]
    assert sorted(unmapped) == [2, 3]
    feeds = json.loads((raw / "schedule/feed.json").read_text())
    assert {feed["employee_id"]: len(feed["weekly_capacity"]) for feed in feeds} == {
        "E-1001": 8, "E-2045": 8, "E-3012": 8,
    }
    first = next(feed for feed in feeds if feed["employee_id"] == "E-1001")
    for week_start in ("2026-12-21", "2026-12-28"):
        week = next(week for week in first["weekly_capacity"] if week["week_start"] == week_start)
        end = (date.fromisoformat(week_start) + timedelta(days=6)).isoformat()
        hours = week["available_hours"]
        for window in first["high_load_windows"]:
            if window["start"] <= end and window["end"] >= week_start:
                hours *= window["capacity_multiplier"]
        assert hours == 1.5

    modules = json.loads((raw / "catalogue/modules.json").read_text(encoding="utf-8"))
    skills = {row["skill"] for module in modules for row in module["skills"]}
    rubrics = json.loads((raw / "catalogue/rubrics.json").read_text())
    assert len(modules) >= 12
    assert {rubric["rubric_id"] for rubric in rubrics} == {"RUB-HANDSON", "RUB-DEMO", "RUB-REVIEW"}
    assert {module["eval_template_id"] for module in modules} <= {rubric["rubric_id"] for rubric in rubrics}
    for source in (raw / "profiles").glob("*.json"):
        record = json.loads(source.read_text(encoding="utf-8"))
        roles = [record["jd"]]
        if record["track"] == "promotion":
            roles.append(record["evidence"]["current_role_jd"])
        assert all(row["skill"] in skills for role in roles for row in role["required_skills"])
    prereqs = {module["module_id"]: module["prerequisites"] for module in modules}
    for first, middle, last in (
        ("MOD-GCP-01", "MOD-BQ-01", "MOD-DBT-02"), ("MOD-AIR-01", "MOD-AIR-02", "MOD-SYS-02"),
    ):
        assert first in prereqs[middle] and middle in prereqs[last]
