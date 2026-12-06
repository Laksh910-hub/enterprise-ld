from pathlib import Path

import duckdb

from ..connectors import GATE_LOG
from ..schema import Schemas


FEATURE_COLUMNS = """
    NULL::VARCHAR AS case_id, NULL::VARCHAR AS computed_at, NULL::VARCHAR AS as_of_date,
    NULL::STRUCT(
        skill_gaps STRUCT(skill VARCHAR, evidence_level BIGINT, min_level BIGINT,
                          gap BIGINT, criticality DOUBLE, urgency DOUBLE)[],
        promotion_readiness DOUBLE, stack_delta BIGINT, ramp_up_urgency DOUBLE,
        week1_unsaid_delta STRUCT(unmapped_count BIGINT, avg_severity DOUBLE)
    ) AS gap_features,
    NULL::STRUCT(
        weekly_capacity STRUCT(week_start VARCHAR, effective_hours DOUBLE)[],
        high_load_window_count BIGINT
    ) AS capacity_features
"""
GATE_COLUMNS = """
    {'record_id': 'VARCHAR', 'source': 'VARCHAR', 'evaluated_at': 'VARCHAR',
     'gate_results': 'STRUCT(gate VARCHAR, status VARCHAR, reason_codes VARCHAR[],
                             masked_fields VARCHAR[])[]',
     'final': 'VARCHAR', 'fallback_action': 'VARCHAR'}
"""
QUERY_DIR = Path(__file__).with_name("sql")


def _literal(path):
    return "'" + path.resolve().as_posix().replace("'", "''") + "'"


def build_olap(root):
    import pyarrow as pa

    root = Path(root)
    silver = root / "data/silver"
    database = root / "storage/olap.duckdb"
    database.parent.mkdir(parents=True, exist_ok=True)
    profile_schema = Schemas().arrow_schema("profile")
    with duckdb.connect(str(database)) as connection:
        with_profiles = any((silver / "profiles").glob("*.parquet"))
        connection.register("empty_profiles", pa.Table.from_pylist([], schema=profile_schema))
        if with_profiles:
            profiles = f"SELECT * FROM read_parquet({_literal(silver / 'profiles/*.parquet')}, union_by_name := true)"
        else:
            columns = connection.execute("DESCRIBE SELECT * FROM empty_profiles").fetchall()
            projection = ", ".join(f'NULL::{column_type} AS "{name}"' for name, column_type, *_ in columns)
            profiles = f"SELECT {projection} WHERE false"
        if any((silver / "features").glob("*.parquet")):
            features = f"""
                SELECT f.* FROM read_parquet({_literal(silver / 'features/*.parquet')}, union_by_name := true) f
                SEMI JOIN v_employee_profiles p ON p.case_id = f.case_id
            """
        else:
            features = f"SELECT {FEATURE_COLUMNS} WHERE false"

        gate_log = root / GATE_LOG
        if gate_log.is_file() and gate_log.stat().st_size:
            quarantine = f"""
                SELECT record_id, source, evaluated_at, gate_results, final, fallback_action
                FROM read_json({_literal(gate_log)}, format := 'newline_delimited', columns := {GATE_COLUMNS})
                WHERE final = 'quarantine'
            """
        else:
            quarantine = """
                SELECT NULL::VARCHAR AS record_id, NULL::VARCHAR AS source, NULL::VARCHAR AS evaluated_at,
                       NULL::STRUCT(gate VARCHAR, status VARCHAR, reason_codes VARCHAR[],
                                    masked_fields VARCHAR[])[] AS gate_results,
                       NULL::VARCHAR AS final, NULL::VARCHAR AS fallback_action
                WHERE false
            """

        connection.begin()
        connection.execute(f"CREATE OR REPLACE VIEW v_employee_profiles AS {profiles}")
        connection.execute(f"CREATE OR REPLACE VIEW v_feature_vectors AS {features}")
        connection.execute("""
            CREATE OR REPLACE VIEW v_gap_summary AS
            SELECT f.case_id, entry.skill, entry.gap, entry.urgency
            FROM v_feature_vectors f, UNNEST(f.gap_features.skill_gaps) AS gaps(entry)
        """)
        connection.execute(f"CREATE OR REPLACE VIEW v_quarantine_log AS {quarantine}")
        connection.commit()
    return database


def run_queries(database):
    with duckdb.connect(str(database), read_only=True) as connection:
        return {
            path.stem: connection.execute(path.read_text(encoding="utf-8")).fetchall()
            for path in sorted(QUERY_DIR.glob("*.sql"))
        }
