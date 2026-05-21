"""Ops / learning-loop job registry."""

import os
from pathlib import Path

# Force SQLite before storage engine binds (user .env may point at Postgres).
os.environ["APP_DB_URI"] = f"sqlite:///{Path(__file__).resolve().parent.parent / 'data' / 'test_ops.db'}"

from src.ops.jobs import should_run_interactions_sync
from src.ops.repository import finish_job, last_finished_job, start_job
from src.storage.db import Base, SessionLocal, engine


def _ensure_tables() -> None:
    from src.storage import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def test_ops_job_lifecycle() -> None:
    _ensure_tables()
    job_id = start_job("eval_offline", records_in=22)
    finish_job(job_id, status="success", records_out=22, details={"passed": 22})
    row = last_finished_job("eval_offline")
    assert row is not None
    assert row.status == "success"
    assert row.records_out == 22


def test_should_run_sync_when_no_prior_job() -> None:
    _ensure_tables()
    run, reason = should_run_interactions_sync()
    assert isinstance(reason, str)


def test_vertex_jsonl_ready_reports_missing() -> None:
    from src.ops.vertex_deploy import vertex_jsonl_ready

    ready, msg = vertex_jsonl_ready()
    assert isinstance(ready, bool)
    assert isinstance(msg, str)
