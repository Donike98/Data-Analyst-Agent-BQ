#!/usr/bin/env python3
"""CLI wrapper — logic lives in src.golden_bucket.interactions.sync_interactions."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync past interactions index")
    parser.add_argument("--local-only", action="store_true", help="Skip GCS upload")
    args = parser.parse_args()

    from src.golden_bucket.interactions import sync_interactions

    result = sync_interactions(upload_gcs=not args.local_only)
    if result["status"] == "empty":
        print("No successful trace_runs yet. Run retail api or POST /v1/chat/query first.")
        return

    print(f"Indexed {result['count']} interactions")
    print(f"  index: {result['index_path']}")
    print(f"  jsonl: {result['jsonl_path']}")
    if result["gcs_uploaded"]:
        for uri in result["gcs_uris"]:
            print(f"  gcs:   {uri}")
    else:
        print("GCS upload skipped. Deploy JSONL to Vertex — docs/SETUP.md")


if __name__ == "__main__":
    main()
