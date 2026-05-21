"""Ops endpoints: learning-loop status and manual trigger (production)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException

from src.ops.jobs import run_full_learn_cycle
from src.ops.status import get_learning_loop_status
from src.settings import OPS_API_KEY

router = APIRouter(prefix="/v1/ops", tags=["ops"])


def _require_ops_key(x_ops_key: str | None = Header(default=None, alias="X-Ops-Key")) -> None:
    if not OPS_API_KEY:
        return  # dev: open when unset
    if x_ops_key != OPS_API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Ops-Key")


@router.get("/learning")
def learning_status(_: None = Depends(_require_ops_key)) -> dict:
    """Dashboard: trace backlog, last sync/eval jobs, worker config."""
    return get_learning_loop_status()


@router.post("/learning/run")
def trigger_learn_cycle(
    force: bool = False,
    with_golden: bool = False,
    skip_eval: bool = False,
    vertex_deploy: bool = False,
    vertex_deploy_full: bool = False,
    _: None = Depends(_require_ops_key),
) -> dict:
    """Manual learn cycle (same as `python scripts/ops_learn.py run`)."""
    results = run_full_learn_cycle(
        force=force,
        skip_eval=skip_eval,
        with_golden=with_golden,
        vertex_deploy=vertex_deploy,
        vertex_deploy_full=vertex_deploy_full,
    )
    return {
        "jobs": [
            {
                "job_type": r.job_type,
                "status": r.status,
                "records_in": r.records_in,
                "records_out": r.records_out,
                "error_message": r.error_message[:500],
            }
            for r in results
        ]
    }
