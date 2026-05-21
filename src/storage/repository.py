from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.settings import DELETE_CONFIRM_TTL_MINUTES
from src.storage.models import (
    AuditEvent,
    DeleteConfirmation,
    Message,
    Report,
    ReportArtifact,
    TraceArtifact,
    TraceRun,
    Thread,
    User,
)


def ensure_user(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if user is None:
        user = User(id=user_id)
        db.add(user)
        db.flush()
    return user


def ensure_thread(db: Session, thread_id: str, user_id: str) -> Thread:
    ensure_user(db, user_id)
    thread = db.get(Thread, thread_id)
    if thread is None:
        thread = Thread(id=thread_id, user_id=user_id)
        db.add(thread)
    else:
        thread.updated_at = datetime.utcnow()
    db.flush()
    return thread


def create_message(db: Session, *, thread_id: str, role: str, content: str, trace_id: str = "") -> Message:
    message = Message(thread_id=thread_id, role=role, content=content, trace_id=trace_id)
    db.add(message)
    thread = db.get(Thread, thread_id)
    if thread is not None:
        thread.updated_at = datetime.utcnow()
    db.flush()
    return message


def list_messages(db: Session, *, thread_id: str, user_id: str) -> list[Message]:
    thread = db.get(Thread, thread_id)
    if thread is None or thread.user_id != user_id:
        return []
    stmt = select(Message).where(Message.thread_id == thread_id).order_by(Message.id.asc())
    return list(db.scalars(stmt))


def list_trace_runs_for_thread(
    db: Session,
    *,
    thread_id: str,
    user_id: str,
    limit: int = 10,
) -> list[TraceRun]:
    thread = db.get(Thread, thread_id)
    if thread is None or thread.user_id != user_id:
        return []
    stmt = (
        select(TraceRun)
        .where(TraceRun.thread_id == thread_id, TraceRun.user_id == user_id)
        .order_by(TraceRun.created_at.asc())
    )
    rows = list(db.scalars(stmt))
    if limit and len(rows) > limit:
        rows = rows[-limit:]
    return rows


def create_report(
    db: Session,
    *,
    user_id: str,
    thread_id: str,
    title: str,
    body: str,
    trace_id: str = "",
    question: str = "",
) -> Report:
    report = Report(user_id=user_id, thread_id=thread_id, title=title, body=body, trace_id=trace_id)
    db.add(report)
    db.flush()
    if question:
        db.add(ReportArtifact(report_id=report.id, artifact_type="question", content=question))
    if trace_id:
        db.add(ReportArtifact(report_id=report.id, artifact_type="trace_id", content=trace_id))
    db.add(
        AuditEvent(
            user_id=user_id,
            event_type="report_saved",
            target_id=str(report.id),
            details=title[:255],
        )
    )
    db.flush()
    return report


def persist_turn_trace(
    *,
    trace_id: str,
    user_id: str,
    thread_id: str,
    question: str,
    answer: str,
    intent: str,
    outcome: str,
    latency_ms: float,
    events: list[dict] | None = None,
) -> None:
    """Persist successful/failed turns to app DB (CLI + API learning loop)."""
    from src.storage.db import SessionLocal

    db = SessionLocal()
    try:
        ensure_thread(db, thread_id, user_id)
        create_trace_run(
            db,
            trace_id=trace_id,
            user_id=user_id,
            thread_id=thread_id,
            question=question,
            answer=answer,
            intent=intent,
            outcome=outcome,
            latency_ms=latency_ms,
            events=events,
        )
        create_message(
            db,
            thread_id=thread_id,
            role="user",
            content=question,
            trace_id=trace_id,
        )
        create_message(
            db,
            thread_id=thread_id,
            role="assistant",
            content=answer,
            trace_id=trace_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def create_trace_run(
    db: Session,
    *,
    trace_id: str,
    user_id: str,
    thread_id: str,
    question: str,
    answer: str,
    intent: str,
    outcome: str,
    latency_ms: float,
    events: list[dict] | None = None,
) -> TraceRun:
    trace = TraceRun(
        trace_id=trace_id,
        user_id=user_id,
        thread_id=thread_id,
        question=question,
        answer=answer,
        intent=intent,
        outcome=outcome,
        latency_ms=int(round(latency_ms)),
    )
    db.add(trace)
    db.flush()
    for event in events or []:
        db.add(
            TraceArtifact(
                trace_id=trace_id,
                artifact_type=event.get("event", "event"),
                content=json.dumps(event.get("payload", {}), default=str),
            )
        )
    db.add(
        AuditEvent(
            user_id=user_id,
            event_type="trace_saved",
            target_id=trace_id,
            details=f"intent={intent} outcome={outcome}",
        )
    )
    db.flush()
    return trace


def list_reports(db: Session, *, user_id: str) -> list[Report]:
    stmt = (
        select(Report)
        .where(Report.user_id == user_id, Report.deleted.is_(False))
        .order_by(Report.created_at.desc())
    )
    return list(db.scalars(stmt))


def get_report(db: Session, *, report_id: int, user_id: str) -> Report | None:
    report = db.get(Report, report_id)
    if report is None or report.user_id != user_id or report.deleted:
        return None
    return report


def create_delete_confirmation(db: Session, *, user_id: str, query_text: str) -> tuple[DeleteConfirmation, list[Report]]:
    stmt = (
        select(Report)
        .where(
            Report.user_id == user_id,
            Report.deleted.is_(False),
            Report.body.ilike(f"%{query_text}%"),
        )
        .order_by(Report.created_at.desc())
    )
    reports = list(db.scalars(stmt))
    token = uuid.uuid4().hex[:12]
    confirmation = DeleteConfirmation(
        token=token,
        user_id=user_id,
        query_text=query_text,
        report_ids_csv=",".join(str(report.id) for report in reports),
        expires_at=datetime.utcnow() + timedelta(minutes=DELETE_CONFIRM_TTL_MINUTES),
    )
    db.add(confirmation)
    db.add(
        AuditEvent(
            user_id=user_id,
            event_type="delete_preview_created",
            target_id=token,
            details=query_text[:255],
        )
    )
    db.flush()
    return confirmation, reports


def execute_delete_confirmation(db: Session, *, user_id: str, token: str) -> tuple[int, str]:
    confirmation = db.get(DeleteConfirmation, token)
    if confirmation is None or confirmation.user_id != user_id:
        raise ValueError("Delete confirmation token not found.")
    if confirmation.used:
        raise ValueError("Delete confirmation token has already been used.")
    if confirmation.expires_at < datetime.utcnow():
        raise ValueError("Delete confirmation token has expired.")

    ids = [int(part) for part in confirmation.report_ids_csv.split(",") if part.strip()]
    if not ids:
        confirmation.used = True
        db.add(
            AuditEvent(
                user_id=user_id,
                event_type="delete_confirmed_noop",
                target_id=token,
                details=confirmation.query_text[:255],
            )
        )
        db.flush()
        return 0, confirmation.query_text

    stmt = select(Report).where(Report.user_id == user_id, Report.id.in_(ids), Report.deleted.is_(False))
    reports = list(db.scalars(stmt))
    for report in reports:
        report.deleted = True
        report.updated_at = datetime.utcnow()

    confirmation.used = True
    db.add(
        AuditEvent(
            user_id=user_id,
            event_type="delete_confirmed",
            target_id=token,
            details=f"query={confirmation.query_text[:200]} deleted={len(reports)}",
        )
    )
    db.flush()
    return len(reports), confirmation.query_text
