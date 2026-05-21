"""Learning-loop jobs."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from typing import Any

from src.ops import repository as ops_repo
from src.settings import (
    GCS_GOLDEN_BUCKET,
    LEARNING_MIN_NEW_TRACES,
    LEARNING_RUN_EVAL_ON_SYNC,
    LEARNING_UPLOAD_GCS,
    LEARNING_VERTEX_DEPLOY,
    ROOT,
    VERTEX_DEPLOY_SKIP_ENDPOINT,
    VERTEX_INTERACTIONS_INDEX_ID,
    VERTEX_TRIOS_INDEX_ID,
)


@dataclass
class JobResult:
    job_type: str
    status: str  # success | failed | skipped
    records_in: int = 0
    records_out: int = 0
    details: dict[str, Any] = field(default_factory=dict)
    error_message: str = ""


def _record(job_type: str, result: JobResult) -> JobResult:
    job_id = ops_repo.start_job(job_type, records_in=result.records_in)
    ops_repo.finish_job(
        job_id,
        status=result.status,
        records_out=result.records_out,
        details=result.details,
        error_message=result.error_message,
    )
    return result


def run_offline_eval() -> JobResult:
    """Regression gate — must pass before promoting interaction index."""
    cmd = [sys.executable, str(ROOT / "scripts" / "run_eval.py")]
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT))
    details = {"stdout_tail": proc.stdout[-2000:], "returncode": proc.returncode}
    if proc.returncode == 0:
        return _record(
            "eval_offline",
            JobResult(
                job_type="eval_offline",
                status="success",
                details=details,
            ),
        )
    return _record(
        "eval_offline",
        JobResult(
            job_type="eval_offline",
            status="failed",
            details=details,
            error_message=proc.stderr[-1000:] or "offline eval failed",
        ),
    )


def run_interactions_sync(*, local_only: bool | None = None) -> JobResult:
    from src.golden_bucket.interactions import sync_interactions
    from src.settings import GCS_GOLDEN_BUCKET as bucket

    upload = LEARNING_UPLOAD_GCS and bucket and not (local_only is True)
    try:
        result = sync_interactions(upload_gcs=upload)
    except Exception as e:
        return _record(
            "interactions_sync",
            JobResult(
                job_type="interactions_sync",
                status="failed",
                error_message=str(e),
            ),
        )

    if result["status"] == "empty":
        return _record(
            "interactions_sync",
            JobResult(
                job_type="interactions_sync",
                status="skipped",
                records_in=0,
                details={"reason": "no_successful_trace_runs"},
            ),
        )

    count = int(result["count"])
    return _record(
        "interactions_sync",
        JobResult(
            job_type="interactions_sync",
            status="success",
            records_in=count,
            records_out=count,
            details={
                "index_path": result["index_path"],
                "jsonl_path": result["jsonl_path"],
                "gcs_uploaded": result["gcs_uploaded"],
                "gcs_uris": result["gcs_uris"],
            },
        ),
    )


def run_golden_sync(*, local_only: bool = False) -> JobResult:
    cmd = [sys.executable, str(ROOT / "scripts" / "golden_bucket_sync.py")]
    if local_only or not GCS_GOLDEN_BUCKET:
        cmd.append("--local-only")
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT))
    details = {"stdout_tail": proc.stdout[-2000:], "returncode": proc.returncode}
    if proc.returncode == 0:
        return _record(
            "golden_sync",
            JobResult(job_type="golden_sync", status="success", details=details),
        )
    return _record(
        "golden_sync",
        JobResult(
            job_type="golden_sync",
            status="failed",
            details=details,
            error_message=proc.stderr[-1000:] or "golden_bucket_sync failed",
        ),
    )


def should_run_interactions_sync() -> tuple[bool, str]:
    last = ops_repo.last_finished_job("interactions_sync")
    pending = ops_repo.count_success_traces_since(
        last.finished_at if last and last.finished_at else None
    )
    if pending < LEARNING_MIN_NEW_TRACES:
        return False, f"only {pending} new traces (min {LEARNING_MIN_NEW_TRACES})"
    return True, f"{pending} new traces since last sync"


def run_vertex_deploy(
    *,
    full_create: bool = False,
    skip_endpoint: bool | None = None,
) -> JobResult:
    """Run Vertex index deployment or update."""
    from src.ops.vertex_deploy import (
        run_vertex_full_deploy,
        run_vertex_index_update,
        vertex_jsonl_ready,
    )

    skip_ep = VERTEX_DEPLOY_SKIP_ENDPOINT if skip_endpoint is None else skip_endpoint
    ready, ready_msg = vertex_jsonl_ready()
    if not ready:
        return _record(
            "vertex_deploy",
            JobResult(
                job_type="vertex_deploy",
                status="skipped",
                details={"reason": ready_msg},
            ),
        )

    try:
        if full_create or not (VERTEX_TRIOS_INDEX_ID and VERTEX_INTERACTIONS_INDEX_ID):
            details = run_vertex_full_deploy(skip_endpoint=skip_ep)
            if not full_create and not (VERTEX_TRIOS_INDEX_ID and VERTEX_INTERACTIONS_INDEX_ID):
                details["hint"] = (
                    "Set VERTEX_TRIOS_INDEX_ID / VERTEX_INTERACTIONS_INDEX_ID in .env "
                    "for faster weekly updates."
                )
        else:
            details = run_vertex_index_update()
        return _record(
            "vertex_deploy",
            JobResult(
                job_type="vertex_deploy",
                status="success",
                details=details,
            ),
        )
    except Exception as e:
        return _record(
            "vertex_deploy",
            JobResult(
                job_type="vertex_deploy",
                status="failed",
                error_message=str(e),
            ),
        )


def run_full_learn_cycle(
    *,
    force: bool = False,
    skip_eval: bool = False,
    with_golden: bool = False,
    vertex_deploy: bool = False,
    vertex_deploy_full: bool = False,
) -> list[JobResult]:
    """Run the full learning cycle."""
    results: list[JobResult] = []

    if LEARNING_RUN_EVAL_ON_SYNC and not skip_eval:
        eval_result = run_offline_eval()
        results.append(eval_result)
        if eval_result.status != "success":
            return results

    run_sync, reason = should_run_interactions_sync()
    if force or run_sync:
        sync_result = run_interactions_sync()
        results.append(sync_result)
    else:
        sync_result = _record(
            "interactions_sync",
            JobResult(
                job_type="interactions_sync",
                status="skipped",
                details={"reason": reason},
            ),
        )
        results.append(sync_result)

    if with_golden:
        golden_result = run_golden_sync()
        results.append(golden_result)
        if golden_result.status != "success":
            return results

    do_vertex = vertex_deploy or LEARNING_VERTEX_DEPLOY
    if do_vertex:
        if with_golden or force or sync_result.status == "success":
            results.append(run_vertex_deploy(full_create=vertex_deploy_full))
        else:
            results.append(
                _record(
                    "vertex_deploy",
                    JobResult(
                        job_type="vertex_deploy",
                        status="skipped",
                        details={"reason": "interactions/golden sync did not succeed"},
                    ),
                )
            )

    return results
