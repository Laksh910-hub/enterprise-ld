import duckdb

from src.ingestion.connectors import ingest
from src.ingestion.demo import seed_demo_features, write_mock_gate_results
from src.ingestion.router import route
from src.ingestion.storage.olap import build_olap, run_queries
from src.ingestion.storage.vector import build_vector_store, open_store


def test_chroma_collections_populated(owner_a_root):
    root = owner_a_root
    ingest(root)
    write_mock_gate_results(root)
    route(root)
    counts = build_vector_store(root)
    assert counts == {"jd_documents": 4, "module_catalogue": 16, "rubric_templates": 3, "poc_guides": 1}
    client = open_store(root)
    collection = client.get_collection("module_catalogue")
    assert all(item["module_id"] and item["source_sha256"] for item in collection.get()["metadatas"])
    results = collection.query(query_texts=["dbt"], n_results=2)
    assert {item["module_id"] for item in results["metadatas"][0]} == {"MOD-DBT-01", "MOD-DBT-02"}
    assert all("dbt" in item["skills"] for item in results["metadatas"][0])
    assert build_vector_store(root) == counts


def test_duckdb_views_queryable(owner_a_root):
    root = owner_a_root
    ingest(root)
    write_mock_gate_results(root)
    route(root)
    database = build_olap(root)
    assert run_queries(database)["02_gap_summary"] == []
    seed_demo_features(root)
    results = run_queries(build_olap(root))
    assert len(results["01_employee_profiles"]) == 3
    assert {row[1]: row[2] for row in results["02_gap_summary"]} == {"sql": 1, "dbt": 2, "dashboarding": 2}
    assert {row[0] for row in results["03_quarantine_log"]} == {"case-4-malformed"}
    assert sum(len(row[3]) for row in results["03_quarantine_log"]) == 6
    with duckdb.connect(str(database), read_only=True) as connection:
        assert connection.execute("SELECT count(*) FROM v_feature_vectors").fetchone() == (1,)
