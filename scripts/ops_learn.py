#!/usr/bin/env python3
"""
Production learning-loop CLI (replaces ad-hoc manual steps).

  python scripts/ops_learn.py status
  python scripts/ops_learn.py run              # eval → interactions sync (if threshold)
  python scripts/ops_learn.py run --force      # sync regardless of new trace count
  python scripts/ops_learn.py run --with-golden # also golden_bucket_sync
  python scripts/ops_learn.py run --vertex-deploy # GCS sync + Vertex index update
  python scripts/ops_learn.py vertex-deploy       # Vertex only (after sync)
  python scripts/ops_learn.py sync-interactions
  python scripts/ops_learn.py sync-golden
  python scripts/ops_learn.py eval
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Retail agent continuous improvement (production ops)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="JSON status for dashboards / health")

    run_p = sub.add_parser("run", help="Full learn cycle (eval gate + sync)")
    run_p.add_argument("--force", action="store_true", help="Sync even if few new traces")
    run_p.add_argument("--skip-eval", action="store_true", help="Skip offline regression gate")
    run_p.add_argument("--with-golden", action="store_true", help="Run golden_bucket_sync too")
    run_p.add_argument(
        "--vertex-deploy",
        action="store_true",
        help="After sync: update Vertex AI Vector Search indexes (batch, ~20-60 min)",
    )
    run_p.add_argument(
        "--vertex-deploy-full",
        action="store_true",
        help="Create new Vertex indexes (first-time); use --vertex-deploy for weekly update",
    )

    vd = sub.add_parser("vertex-deploy", help="Vertex index update only (requires JSONL + index IDs)")
    vd.add_argument(
        "--full-create",
        action="store_true",
        help="Run full deploy_vertex_search.py instead of index update",
    )

    sub.add_parser("sync-interactions", help="Rebuild interactions index from trace_runs")
    sub.add_parser("sync-golden", help="Run golden_bucket_sync.py")
    sub.add_parser("eval", help="Offline eval regression (run_eval.py)")

    args = parser.parse_args()

    from src.ops.jobs import (
        run_full_learn_cycle,
        run_golden_sync,
        run_interactions_sync,
        run_offline_eval,
        run_vertex_deploy,
    )
    from src.ops.status import get_learning_loop_status

    if args.command == "status":
        print(json.dumps(get_learning_loop_status(), indent=2))
        return

    if args.command == "eval":
        r = run_offline_eval()
        _exit(r)

    if args.command == "sync-interactions":
        r = run_interactions_sync()
        _exit(r)

    if args.command == "sync-golden":
        r = run_golden_sync()
        _exit(r)

    if args.command == "vertex-deploy":
        r = run_vertex_deploy(full_create=args.full_create)
        _exit(r)

    if args.command == "run":
        results = run_full_learn_cycle(
            force=args.force,
            skip_eval=args.skip_eval,
            with_golden=args.with_golden,
            vertex_deploy=args.vertex_deploy,
            vertex_deploy_full=args.vertex_deploy_full,
        )
        failed = [r for r in results if r.status == "failed"]
        for r in results:
            print(f"{r.job_type}: {r.status} (in={r.records_in} out={r.records_out})")
            if r.error_message:
                print(f"  error: {r.error_message[:300]}")
        sys.exit(1 if failed else 0)


def _exit(result) -> None:
    print(f"{result.job_type}: {result.status}")
    if result.error_message:
        print(result.error_message[:500])
    sys.exit(0 if result.status in ("success", "skipped") else 1)


if __name__ == "__main__":
    main()
