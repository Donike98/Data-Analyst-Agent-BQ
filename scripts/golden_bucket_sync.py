#!/usr/bin/env python3
"""
Sync Golden Bucket to GCS data lake and build embedding index.

Pipeline:
  golden_trios.json → embed → trios_index.json → GCS (+ JSONL for Vertex Vector Search)

Usage:
  python scripts/golden_bucket_sync.py
  python scripts/golden_bucket_sync.py --local-only   # index only, no GCS
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")


def main() -> None:
    parser = argparse.ArgumentParser(description="Golden Bucket GCS sync + index")
    parser.add_argument(
        "--local-only",
        action="store_true",
        help="Build local embedding index only (skip GCS upload)",
    )
    args = parser.parse_args()

    from src.golden_bucket.gcs import (
        upload_index_file,
        upload_trios_file,
        upload_vertex_jsonl,
    )
    from src.golden_bucket.indexer import export_vertex_jsonl, write_index
    from src.settings import (
        GCS_GOLDEN_BUCKET,
        GOLDEN_INDEX_CACHE,
        GOLDEN_INDEX_VERTEX_JSONL,
        GOLDEN_TRIOS_PATH,
    )

    print(f"1. Source trios: {GOLDEN_TRIOS_PATH}")
    index_path = write_index()
    print(f"2. Built embedding index: {index_path} ({index_path.stat().st_size // 1024} KB)")

    jsonl = export_vertex_jsonl(index_path, GOLDEN_INDEX_VERTEX_JSONL)
    print(f"3. Vertex JSONL export: {jsonl}")

    if args.local_only:
        print("Done (local only). Set GCS_GOLDEN_BUCKET and re-run to upload.")
        return

    if not GCS_GOLDEN_BUCKET:
        print("GCS_GOLDEN_BUCKET not set — skipping upload.")
        print("Add to .env: GCS_GOLDEN_BUCKET=your-bucket-name")
        return

    try:
        uri1 = upload_trios_file(GOLDEN_TRIOS_PATH)
        print(f"4. Uploaded trios → {uri1}")
        uri2 = upload_index_file(index_path)
        print(f"5. Uploaded index → {uri2}")
        uri3 = upload_vertex_jsonl(jsonl)
        print(f"6. Uploaded Vertex JSONL (trios) → {uri3}")
        print("\nDone. Use GOLDEN_BUCKET_MODE=vertex or gcs in .env")
        print("Deploy trios JSONL to Vertex — see docs/SETUP.md")
    except Exception as e:
        err = str(e).lower()
        print("\nGCS upload failed.")
        if "does not exist" in err or "notfound" in err or "404" in err:
            print(
                f"\nBucket gs://{GCS_GOLDEN_BUCKET} does not exist yet.\n"
                "Run: gcloud auth application-default login\n"
                f"  gcloud storage buckets create gs://{GCS_GOLDEN_BUCKET} --location=us-central1\n"
                "  python scripts/golden_bucket_sync.py\n"
            )
        else:
            print(f"Error: {e}")
        print(
            "\nYou can still run the agent with local index:\n"
            "  GOLDEN_BUCKET_MODE=local\n"
            "  python -m src.cli"
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
