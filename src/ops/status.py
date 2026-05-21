"""Learning-loop status for health checks and ops dashboards."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.ops import repository as ops_repo
from src.settings import (
    GCS_GOLDEN_BUCKET,
    INTERACTIONS_SEARCH_MODE,
    LEARNING_MIN_NEW_TRACES,
    LEARNING_SYNC_INTERVAL_HOURS,
    LEARNING_WORKER_ENABLED,
)


def _job_summary(job_type: str) -> dict[str, Any]:
    row = ops_repo.last_finished_job(job_type)
    if not row:
        return {"job_type": job_type, "last_success_at": None, "records_out": 0}
    return {
        "job_type": job_type,
        "last_success_at": row.finished_at.isoformat() if row.finished_at else None,
        "records_out": row.records_out,
        "details": row.details_json[:500] if row.details_json else "",
    }


def get_learning_loop_status() -> dict[str, Any]:
    last_sync = ops_repo.last_finished_job("interactions_sync")
    since = last_sync.finished_at if last_sync and last_sync.finished_at else None
    pending = ops_repo.count_success_traces_since(since)
    total = ops_repo.total_success_traces()

    return {
        "worker_enabled": LEARNING_WORKER_ENABLED,
        "sync_interval_hours": LEARNING_SYNC_INTERVAL_HOURS,
        "min_new_traces": LEARNING_MIN_NEW_TRACES,
        "interactions_search_mode": INTERACTIONS_SEARCH_MODE,
        "gcs_bucket_configured": bool(GCS_GOLDEN_BUCKET),
        "trace_runs_success_total": total,
        "trace_runs_pending_sync": pending,
        "ready_for_sync": pending >= LEARNING_MIN_NEW_TRACES,
        "last_interactions_sync": _job_summary("interactions_sync"),
        "last_eval_offline": _job_summary("eval_offline"),
        "last_golden_sync": _job_summary("golden_sync"),
        "last_vertex_deploy": _job_summary("vertex_deploy"),
        "checked_at": datetime.utcnow().isoformat() + "Z",
    }
