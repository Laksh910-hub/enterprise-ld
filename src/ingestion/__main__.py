import argparse
import json
from collections import Counter
from pathlib import Path

from .connectors import ingest
from .router import route


def main():
    parser = argparse.ArgumentParser(description="Owner A ingestion and storage stages")
    parser.add_argument("stage", choices=("ingest", "route", "storage", "queries", "smoke", "demo"))
    parser.add_argument("--root", type=Path, help="Workspace root containing data/ and storage/")
    args = parser.parse_args()
    if args.stage in ("smoke", "demo"):
        from .demo import run_demo
        run_demo(args.root)
    elif args.stage == "ingest":
        receipts = ingest(args.root or Path.cwd())
        print(json.dumps(dict(Counter(row["status"] for row in receipts))))
    elif args.stage == "route":
        print(json.dumps(route(args.root or Path.cwd())))
    else:
        from .storage.olap import build_olap, run_queries
        root = args.root or Path.cwd()
        if args.stage == "storage":
            from .storage.vector import build_vector_store
            print(json.dumps({"duckdb": str(build_olap(root)), "chroma": build_vector_store(root)}))
        else:
            print(json.dumps(run_queries(root / "storage/olap.duckdb"), indent=2))


if __name__ == "__main__":
    main()
