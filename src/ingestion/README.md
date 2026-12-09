# Owner A · Data ingestion and storage

Run these commands from the team workspace using the Python environment for the project. The prototype was verified on Python 3.14.

```powershell
python -m pip install -r src/ingestion/requirements.txt
python -m pytest -q tests/test_ingestion.py tests/test_storage_layers.py
python -m scripts.run_owner_a_smoke
```

The smoke test creates a fresh `outputs/runs/owner-a-smoke-*/` workspace with Bronze, Silver, DuckDB, and ChromaDB stores. It writes the console output and audit excerpt to `outputs/logs/owner-a-smoke-*.txt`. Use `python -m src.ingestion smoke --root <empty-directory>` to choose a run directory. The mock C6 verdicts and frozen Case 1 C7 fixture are for Owner A's verification. The team will run the final demo after all stages are integrated.

## Deliverable checklist

Paths shown are relative to the project root. Checked items are implemented or generated at the linked location. The unchecked items are team integration outputs.

### Raw sources and Bronze

- [x] [`data/raw/profiles/case-1.json`](../../data/raw/profiles/case-1.json) — onboarding.
- [x] [`data/raw/profiles/case-2.json`](../../data/raw/profiles/case-2.json) — promotion, with current and target JDs.
- [x] [`data/raw/profiles/case-3.json`](../../data/raw/profiles/case-3.json) — PoC shift.
- [x] [`data/raw/profiles/case-4.json`](../../data/raw/profiles/case-4.json) — structurally valid fixture with intentional quality failures.
- [x] [`data/raw/catalogue/modules.json`](../../data/raw/catalogue/modules.json) — 16 modules and prerequisite chains.
- [x] [`data/raw/catalogue/rubrics.json`](../../data/raw/catalogue/rubrics.json) — three evaluation templates.
- [x] [`data/raw/schedule/feed.json`](../../data/raw/schedule/feed.json) — eight weeks for each valid employee and zero rows for E-4044. See Owner C's note below for the Dec 28 discrepancy.
- [x] [`data/raw/adhoc/kt-notes-e1001.json`](../../data/raw/adhoc/kt-notes-e1001.json) — reconciled handover.
- [x] [`data/raw/adhoc/meeting-notes-e1001.json`](../../data/raw/adhoc/meeting-notes-e1001.json) — unmatched meeting notes.
- [x] [`data/raw/adhoc/poc-guide-e3012.json`](../../data/raw/adhoc/poc-guide-e3012.json) — Case 3 PoC guide.
- [x] [`data/bronze/`](../../data/bronze/) — 10 timestamped source copies across the four categories.
- [x] [`data/bronze/audit/ingest_log.jsonl`](../../data/bronze/audit/ingest_log.jsonl) — the ten receipts list each Bronze path and SHA-256 checksum.

### Implementation, tests, and report

- [x] [`configs/schemas.yaml`](../../configs/schemas.yaml) — C1–C5 structure validation.
- [x] [`src/ingestion/connectors/base.py`](connectors/base.py) — shared validation, three-attempt backoff, immutable Bronze writes, and audit logging.
- [x] [`src/ingestion/connectors/profiles.py`](connectors/profiles.py) — profile connector.
- [x] [`src/ingestion/connectors/catalogue.py`](connectors/catalogue.py) — module and rubric connector.
- [x] [`src/ingestion/connectors/schedule.py`](connectors/schedule.py) — schedule connector.
- [x] [`src/ingestion/connectors/adhoc.py`](connectors/adhoc.py) — ad hoc document connector.
- [x] [`src/ingestion/router.py`](router.py) — applies C6 decisions and writes Silver Parquet or JSON.
- [x] [`src/ingestion/storage/olap.py`](storage/olap.py) — builds the four DuckDB views.
- [x] [`src/ingestion/storage/sql/01_employee_profiles.sql`](storage/sql/01_employee_profiles.sql) — reads Silver profiles.
- [x] [`src/ingestion/storage/sql/02_gap_summary.sql`](storage/sql/02_gap_summary.sql) — queries `v_gap_summary` and `v_feature_vectors`.
- [x] [`src/ingestion/storage/sql/03_quarantine_log.sql`](storage/sql/03_quarantine_log.sql) — reads C6 quarantine reason codes.
- [x] [`src/ingestion/storage/vector.py`](storage/vector.py) — builds the four ChromaDB collections. The embedding choice is documented below.
- [x] [`tests/test_ingestion.py`](../../tests/test_ingestion.py) — ingestion, retries, provenance, and Silver routing.
- [x] [`tests/test_storage_layers.py`](../../tests/test_storage_layers.py) — DuckDB views, demo queries, and ChromaDB retrieval.
- [x] [`scripts/run_owner_a_smoke.py`](../../scripts/run_owner_a_smoke.py) — isolated end-to-end verification using mock C6 and C7 inputs.
- [x] [`outputs/logs/owner-a-smoke-9zb37sx0.txt`](../../outputs/logs/owner-a-smoke-9zb37sx0.txt) — console output and ingest audit excerpt for the report appendix.
- [x] [`report/02_DATA_INGESTION_AND_STORAGE.md`](../../report/02_DATA_INGESTION_AND_STORAGE.md) — report §2 with ingestion and storage diagrams.

### Generated files and team dependencies

The local smoke run at `outputs/runs/owner-a-smoke-9zb37sx0/` contains the current mock Silver and database files. A fresh checkout can regenerate these files with `python -m scripts.run_owner_a_smoke`. The paths below are their eventual locations in the integrated workspace.

- [ ] `data/bronze/audit/gate_results.jsonl` and `data/quarantine/profiles/case-4-malformed.json` — Owner B publishes the C6 decisions and writes the quarantine envelope.
- [ ] `data/silver/profiles/case-{1-onboarding,2-promotion,3-poc-shift}.parquet` — generate after Owner B's profile passes. Case 4 is excluded from Silver.
- [ ] `data/silver/catalogue/modules.parquet` and `data/silver/catalogue/rubrics.parquet` — ready to generate alongside the integrated Silver run. These reference records have no required B or C input, and the router honors any matching B decision.
- [ ] `data/silver/schedule/{E-1001,E-2045,E-3012}.parquet` — generate after Owner B passes the corresponding profiles.
- [ ] `data/silver/adhoc/{DOC-KT-0007,DOC-MTG-0012,DOC-POC-0021}.json` — generate after Owner B passes both the documents and their linked profiles.
- [ ] `storage/olap.duckdb` — the profile and quarantine views use Silver profiles and Owner B's C6 audit. `v_feature_vectors` and `v_gap_summary` need Owner C's real `data/silver/features/*.parquet`. Refresh the views after C publishes those files.
- [ ] `storage/chroma/` — `jd_documents` and `poc_guides` use the Silver records approved by Owner B. `module_catalogue` and `rubric_templates` use the Silver catalogue. ChromaDB has no Owner C dependency.
