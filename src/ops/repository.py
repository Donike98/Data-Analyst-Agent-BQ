"""Persist ops job runs for audit and scheduling decisions."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import func, select

from src.storage.db import SessionLocal
from src.storage.models import OpsJobRun, TraceRun


def start_job(job_type: str, *, records_in: int = 0) -> int:
    db = SessionLocal()
    try:
        row = OpsJobRun(
            job_type=job_type,
            status="running",
            started_at=datetime.utcnow(),
            records_in=records_in,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row.id
    finally:
        db.close()


def finish_job(
    job_id: int,
    *,
    status: str,
    records_out: int = 0,
    details: dict[str, Any] | None = None,
    error_message: str = "",
) -> None:
    db = SessionLocal()
    try:
        row = db.get(OpsJobRun, job_id)
        if not row:
            return
        row.status = status
        row.finished_at = datetime.utcnow()
        row.records_out = records_out
        row.details_json = json.dumps(details or {})
        row.error_message = error_message[:4000]
        db.commit()
    finally:
        db.close()


def last_finished_job(job_type: str) -> OpsJobRun | None:
    db = SessionLocal()
    try:
        stmt = (
            select(OpsJobRun)
            .where(OpsJobRun.job_type == job_type, OpsJobRun.status == "success")
            .order_by(OpsJobRun.finished_at.desc())
            .limit(1)
        )
        return db.scalars(stmt).first()
    finally:
        db.close()


def count_success_traces_since(since: datetime | None) -> int:
    db = SessionLocal()
    try:
        stmt = select(func.count()).select_from(TraceRun).where(TraceRun.outcome == "success")
        if since is not None:
            stmt = stmt.where(TraceRun.created_at > since)
        return int(db.scalar(stmt) or 0)
    finally:
        db.close()


def total_success_traces() -> int:
    return count_success_traces_since(None)
