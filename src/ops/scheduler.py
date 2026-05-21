"""
Background worker: periodic learning-loop (eval gate + interactions sync).

Run in production:
  LEARNING_WORKER_ENABLED=true python -m src.ops.scheduler

Or via docker compose service `worker`.
"""

from __future__ import annotations

import logging
import time

from dotenv import load_dotenv

from src.settings import LEARNING_SYNC_INTERVAL_HOURS, LEARNING_WORKER_ENABLED, ROOT

load_dotenv(ROOT / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [learning-worker] %(levelname)s %(message)s",
)
log = logging.getLogger("learning_worker")


def run_once() -> None:
    from src.ops.jobs import run_full_learn_cycle

    log.info("Starting scheduled learn cycle")
    results = run_full_learn_cycle()
    for r in results:
        log.info("job=%s status=%s in=%s out=%s", r.job_type, r.status, r.records_in, r.records_out)
        if r.error_message:
            log.warning("job=%s error=%s", r.job_type, r.error_message[:200])


def main() -> None:
    if not LEARNING_WORKER_ENABLED:
        log.error("LEARNING_WORKER_ENABLED is not true — exiting.")
        raise SystemExit(1)

    interval_sec = max(3600.0, LEARNING_SYNC_INTERVAL_HOURS * 3600.0)
    log.info("Worker started; interval=%.1f hours", LEARNING_SYNC_INTERVAL_HOURS)

    while True:
        try:
            run_once()
        except Exception:
            log.exception("Learn cycle failed")
        time.sleep(interval_sec)


if __name__ == "__main__":
    main()
