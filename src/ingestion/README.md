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

## GitHub commit checklist

Run these commands from the root of your team's Git checkout after copying in Owner A's files.

- [ ] Include the four synthetic cases and other source inputs under `data/raw/`, including the intentional Case 4 test fixture.
- [ ] Include the ingestion code, schema, SQL queries, smoke script and fixtures, tests, and report §2.
- [ ] Include `outputs/logs/owner-a-smoke-9zb37sx0.txt`, the text evidence linked by the report.
- [ ] Confirm the staged list excludes `ld-module/`, generated Bronze, Silver, and quarantine data, local databases, smoke run directories, and IDE files. Ignore rules apply to untracked files, so review already tracked paths separately if any were added earlier.

```powershell
$ownerAFiles = @(
    '.gitignore'
    'data/raw/'
    'configs/schemas.yaml'
    'src/ingestion/'
    'scripts/run_owner_a_smoke.py'
    'tests/conftest.py'
    'tests/test_ingestion.py'
    'tests/test_storage_layers.py'
    'tests/fixtures/owner_a/'
    'report/02_DATA_INGESTION_AND_STORAGE.md'
    'outputs/logs/owner-a-smoke-9zb37sx0.txt'
)
git add -- @ownerAFiles
git diff --cached --name-status
```

After reviewing the staged list:

```powershell
git commit -m "Add Owner A ingestion and storage pipeline"
```

## Team integration

Run from the `AAS_1` project root with the team Python environment active. Use the commands in order. Owner B provides the quality-stage command, and Owner C provides the feature-stage command. The commands below are Owner A's entry points.

### 1. Confirm Bronze is ready

If the current raw sources are already in Bronze, proceed to step 2. If Bronze is missing or the raw sources changed, run ingestion first.

```powershell
python -m src.ingestion ingest
```

### 2. Route Silver after Owner B runs the quality stage

Owner B evaluates the current Bronze snapshots and provides these files:

- `data/bronze/audit/gate_results.jsonl` with a current C6 verdict for each of the four profiles and each of the three ad hoc documents. Cases 1–3 and their clean ad hoc documents should pass. Case 4 should receive `final: quarantine`.
- `data/quarantine/profiles/case-4-malformed.json` with the C6 quarantine envelope for manual review. Owner A's router reads the verdict log. Owner B writes the envelope.

Check that both files exist, then route the approved records to `data/silver/`. Owner C needs this step's output to compute features.

```powershell
Get-Item -ErrorAction Stop -LiteralPath 'data/bronze/audit/gate_results.jsonl', 'data/quarantine/profiles/case-4-malformed.json'
python -m src.ingestion route
```

### 3. Build storage after Owner C publishes features

Owner C reads the routed Silver profiles, schedules, and ad hoc documents and publishes these C7 Parquet files:

- `data/silver/features/case-1-onboarding.parquet`
- `data/silver/features/case-2-promotion.parquet`
- `data/silver/features/case-3-poc-shift.parquet`

Check those inputs, then build the databases and run the three demo queries:

```powershell
$featureFiles = @(
    'data/silver/features/case-1-onboarding.parquet'
    'data/silver/features/case-2-promotion.parquet'
    'data/silver/features/case-3-poc-shift.parquet'
)
Get-Item -ErrorAction Stop -LiteralPath $featureFiles
python -m src.ingestion storage
python -m src.ingestion queries
```

This creates `storage/olap.duckdb` and `storage/chroma/` at the project root. You can run `storage` immediately after step 2 if ChromaDB is needed earlier. Run it again once C publishes the feature files to register the DuckDB feature and gap views over those files.

### Handoff details

- **Owner B.** Read successful receipts in `data/bronze/audit/ingest_log.jsonl`. Use the last receipt for each source and load the Bronze bytes at `bronze_path`. Each receipt supplies `source_file` (from `source`), `ingested_at`, and `source_sha256` (from `sha256`) for candidate provenance. Keep the same raw `source` in C6 and set `record_id` to the case ID for a profile or document ID for an ad hoc record. Cases and ad hoc records require matching, current C6 decisions. Emit one decision per record after the batch. Catalogue files are structural reference inputs unless a matching C6 decision exists. An employee's schedule reaches Silver after that employee's profile passes. Owner B writes quarantine envelopes.
- **PII-only passes.** The C6 envelope supplies flagged paths and aggregate reason codes. The Silver projection uses the applicable C6 tokens as the full value of each flagged field. It preserves the other fields. This design protects the original strings when several PII types are reported without a per-field mapping. Complete C6 paths are necessary.
- **Owner C.** Ingest the C1, C4, and C5 records from `data/silver/`. Write C7 files under `data/silver/features/` and rerun `storage` when first populating that directory. `v_gap_summary` expands the C7 gap list and remains empty before C7 files exist. C4 and C13 yield 1.5 hours on both Dec 21 and Dec 28 for E-1001. C7's example shows 6.0 hours on Dec 28. Use the overlap rule with the C4 input pending confirmation of a spec revision.
- **Owner D.** C2 and C3 are available as `data/silver/catalogue/modules.parquet` and `rubrics.parquet`. Use `from src.ingestion.storage.vector import open_store`, then `open_store(root).get_collection("module_catalogue")` and `query(query_texts=[skill], n_results=2)`. Importing this module registers the stored embedding function. Filter results with `skill in metadata["skills"]`. The persisted Chroma collection stores `skills` as a list, and every indexed record carries source provenance.
- **Owner E.** Use the count summaries from `ingest` and `route`, the C16 JSONL audit, and the [report draft](../../report/02_DATA_INGESTION_AND_STORAGE.md). Run the stages in order and serialize them within a batch. Rebuild the DuckDB views after moving the workspace so their paths resolve at the new location.

C6 timestamps have one-second precision and carry no hash. If two different versions of the same source were ingested in the same second, write a gate verdict with a later UTC timestamp so the router can distinguish it from an earlier approval.

The four collections use `aas_skill_text_v1` with cosine similarity. It lowercases tokens, hashes them into 4,096 dimensions with SHA-256, applies log term frequency, and normalizes the result. This keeps retrieval reproducible offline without an API key or model download. Ranking primarily follows shared words, which fits the controlled skill vocabulary. Broader paraphrase retrieval would need evaluation with a semantic model.
