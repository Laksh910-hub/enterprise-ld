# 2. Data Ingestion & Multi-Layer Storage

The L&D prototype ingests four source categories for new-hire onboarding, internal promotion, and temporary assignment changes. It also includes an intentionally malformed case to exercise quality routing. Each source file receives a SHA-256 fingerprint at ingestion. Every derived record retains the original source path, UTC ingestion timestamp, and fingerprint so that a report or retrieval result can be traced back to its input.

## 2.1 Source flows

| Source category | Prototype input | Preparation for downstream use |
|---|---|---|
| Employee and role profiles | Four JSON records with JDs, resume skills, interviews, Week-1 notes, appraisals, 360 feedback, or a PoC brief as applicable | Parse nested evidence, record the as-of date, and retain the current and target JDs separately for promotion. Quality decisions govern profile publication. |
| Learning and evaluation catalogues | 16 modules and three rubric templates | Preserve controlled skill names, learning gains, prerequisites, duration, and rubric IDs. Rubrics carry criterion weights, pass thresholds, and reviewer roles. |
| Schedule and workload signals | Three employee schedules, each with eight weeks of capacity and dated high-load windows | Normalize calendar, workload, and shift signals to weekly base hours and dated multipliers. Preserve both so the scheduling stage can explain an adjusted capacity value. |
| Ad hoc documents | A reporting handover, meeting notes, and a Customer-360 PoC guide | Preserve original text, associate the document with a case and employee, and carry its reconciliation status and confirmed JD responsibility. |

The four connectors share validation, retry, and audit code. Each parses JSON and validates the C1–C5 structure against `configs/schemas.yaml`. The Case 4 document has a valid shape. Its null JD version, empty evidence, missing schedule, and deliberately embedded identifiers are available to the quality stage for semantic checks. Connector validation keeps those checks distinct from file and shape errors.

```mermaid
flowchart LR
    P["Profile connector"] --> B["Bronze<br/>Raw bytes plus audit receipt"]
    C["Catalogue connector"] --> B
    S["Schedule connector"] --> B
    A["Ad hoc connector"] --> B
    B --> G["Quality gates<br/>C6 verdicts"]
    G -->|Pass or masked pass| R["Silver router"]
    G -->|Quarantine| Q["Quarantine envelope<br/>Manual L&D review"]
    B -->|Catalogue and schedule references| R
    R --> L["Silver<br/>Parquet and JSON"]
```

Reads retry up to three times, with increasing delays between I/O failures. The connector records a missing file as `source_missing` after the third attempt and continues with the rest of the batch. Invalid JSON and schema violations are recorded as `invalid_structure`. A successful read writes one new Bronze file with an exclusive create, retaining the exact source bytes. Re-ingesting identical bytes produces a new timestamped copy with the same hash. Before promotion, the router verifies Bronze bytes against the audit receipt. Receipts include connector, source, Bronze path, hash, ingestion time, status, and attempt count. The audit carries file identifiers and status rather than record contents.

## 2.2 Parsing and reconciling narrative evidence

The prototype represents synthetic resumes, interviews, Week-1 observations, appraisals, and PoC briefs as structured JSON with free-text fields. Source authors enter the relevant text and annotate it against the versioned JD. This keeps manual attribution visible in the input. Week-1 observations carry a severity and `maps_to_jd` flag. Case 1 records an undocumented legacy reporting tool and a Friday stakeholder email as two unmapped expectations. The reporting handover is reconciled to “own weekly reporting pack,” while the meeting note remains unmatched. The PoC brief retains the existing AWS and Redshift skill context, GCP target stack, and steering committee deadline. Its guide maps to the Customer-360 BigQuery responsibility and supplies technical steps for the temporary assignment.

The ad hoc connector reads the document envelope and preserves its prose. The Silver router checks that the case and employee agree with a passing profile and verifies the named responsibility against that profile's JD. Pending or unmatched documents carry a null responsibility and `maps_to_jd: false`. This lets downstream features distinguish confirmed role scope from emerging expectations. The prototype demonstrates human annotation and exact lookup against a versioned JD. A production flow that starts with PDFs or raw transcripts would need document extraction and a review step for proposed matches.

## 2.3 Storage and access paths

```mermaid
flowchart LR
    B["Bronze<br/>Immutable JSON and audit"] --> S["Silver<br/>Parquet and ad hoc JSON"]
    B -->|Gate audit| O["OLAP<br/>DuckDB views"]
    S -->|Profiles| O
    S -->|JDs, modules, rubrics, PoC guides| V["Vector store<br/>ChromaDB"]
    S --> F["Feature pipeline"]
    F -->|Offline features| O
    F --> D["Plan and schedule engine"]
    V --> D
    D --> T["OLTP<br/>SQLite active plans, versions, timeline diffs"]
```

| Layer | Physical location | Why it fits the prototype |
|---|---|---|
| Bronze | `data/bronze/<category>/` and `data/bronze/audit/` | Exact bytes and append-only receipts allow the team to verify files and replay a batch. |
| Silver | `data/silver/{profiles,catalogue,schedule,adhoc}/` | Parquet preserves typed lists and nested profile data while supporting column scans. Ad hoc JSON keeps text and reconciliation metadata easy to inspect. |
| OLAP | `storage/olap.duckdb` | DuckDB queries Parquet and JSONL in place without a warehouse service. Views expose passing profiles, offline features, per-skill gaps, and quarantine reason codes. |
| Vector and document | `storage/chroma/` | A persistent local collection per document type keeps text, metadata, and rankable vectors together. The prototype uses local token-hash embeddings and cosine similarity. The catalogue keeps skill metadata for exact filtering after retrieval. |
| OLTP | `storage/oltp.sqlite` | The plan engine's operational contract uses SQLite for active plans, versions, and timeline diffs. Schedule changes and approvals are transactional and can be read independently of analytical views. |

The Silver router matches a verdict to its source and record ID and requires a current decision for profiles and ad hoc documents. Masked passes project tokens at the reported field paths before publication. Quarantine keeps the record out of Silver, and the quality stage retains the envelope for manual review. The storage stage builds the vector index from Silver and exposes the audit’s reason codes in DuckDB. Local file access and batch sequencing form the prototype’s operational boundary. Each Silver file is replaced atomically and the DuckDB views are rebuilt in one transaction. Batch orchestration serializes route and storage refreshes.

## 2.4 Verification and analytical queries

The isolated Owner A smoke test ingested all 10 source files. It published 28 Silver records, covering three profiles, 16 modules, three rubrics, three employee schedules, and three ad hoc documents. The mock C6 decisions quarantined Case 4. ChromaDB contained four JD records including the promotion candidate's current JD, 16 module documents, three rubric templates, and one PoC guide. The gap query uses the frozen C7 fixture to verify the storage interface ahead of the integrated team demo. [Smoke test console and audit evidence](../outputs/logs/owner-a-smoke-9zb37sx0.txt)

| Demo question | View | Query |
|---|---|---|
| Which employee tracks have current JD data in Silver? | `v_employee_profiles` | [Employee profiles](../src/ingestion/storage/sql/01_employee_profiles.sql) |
| Which skill gaps are present and what is their urgency on the feature as-of date? | `v_gap_summary`, `v_feature_vectors` | [Gap summary](../src/ingestion/storage/sql/02_gap_summary.sql) |
| Why was a case quarantined? | `v_quarantine_log` | [Quarantine reasons](../src/ingestion/storage/sql/03_quarantine_log.sql) |

For Case 1, source evidence yields gaps of 1 in SQL, 2 in dbt, and 2 in dashboarding. The schedule feed records six base hours and a quarter-end multiplier of 0.25, yielding 1.5 hours in the week of Dec 21. The same source window extends through Jan 1 and therefore also overlaps the week of Dec 28, yielding 1.5 hours under the C4/C13 rule. The C7 illustration uses 6.0 hours for that week. The prototype retains the C4 window and documents the discrepancy for feature integration.
