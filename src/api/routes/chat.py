from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from src.agent.runner import AgentRunner
from src.api.deps import get_user_id
from src.api.schemas import (
    ChatQueryRequest,
    ChatQueryResponse,
    MessageResponse,
    SessionResponse,
)
from src.llm import QuotaExceededError, format_api_error, is_quota_error
from src.observability import new_trace_id
from src.storage.db import get_db
from src.storage.models import Thread
from src.storage.repository import (
    create_report,
    ensure_thread,
    list_messages,
)

router = APIRouter(prefix="/v1/chat", tags=["chat"])


def _resolve_thread_id(thread_id: str | None, user_id: str) -> str:
    if thread_id:
        return thread_id
    return f"{user_id}-{uuid.uuid4().hex[:8]}"


@router.post("/query", response_model=ChatQueryResponse)
def chat_query(
    payload: ChatQueryRequest,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_user_id),
) -> ChatQueryResponse:
    thread_id = _resolve_thread_id(payload.thread_id, user_id)
    ensure_thread(db, thread_id, user_id)

    runner = AgentRunner(thread_id=thread_id)
    try:
        result = runner.run_detailed(payload.question, user_id=user_id)
    except QuotaExceededError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except Exception as exc:
        if is_quota_error(str(exc)):
            raise HTTPException(status_code=429, detail=format_api_error(exc)) from exc
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    # messages + trace_runs: persisted in AgentRunner.run_detailed → persist_turn_trace

    saved_report_id: int | None = None
    if payload.save_report:
        report = create_report(
            db,
            user_id=user_id,
            thread_id=thread_id,
            title=(payload.question[:255] if payload.question else "Saved report"),
            body=result["answer"],
            trace_id=result["trace_id"],
            question=payload.question,
        )
        saved_report_id = report.id

    db.commit()
    return ChatQueryResponse(
        trace_id=result["trace_id"],
        thread_id=thread_id,
        intent=result["intent"],
        outcome=result["outcome"],
        latency_ms=result["latency_ms"],
        answer=result["answer"],
        saved_report_id=saved_report_id,
    )


@router.get("/session/{thread_id}", response_model=SessionResponse)
def get_session(
    thread_id: str,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_user_id),
) -> SessionResponse:
    thread = db.get(Thread, thread_id)
    if thread is None or thread.user_id != user_id:
        raise HTTPException(status_code=404, detail="Session not found.")

    messages = list_messages(db, thread_id=thread_id, user_id=user_id)
    return SessionResponse(
        thread_id=thread_id,
        messages=[
            MessageResponse(
                role=message.role,
                content=message.content,
                trace_id=message.trace_id,
                created_at=message.created_at,
            )
            for message in messages
        ],
    )
