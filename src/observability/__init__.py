import uuid
from contextvars import ContextVar
from typing import Any

import structlog

structlog.configure(
    processors=[
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ]
)

log = structlog.get_logger()

_trace_id_var: ContextVar[str] = ContextVar("trace_id", default="")
_user_id_var: ContextVar[str] = ContextVar("user_id", default="")
_thread_id_var: ContextVar[str] = ContextVar("thread_id", default="")
_event_buffer_var: ContextVar[list[dict[str, Any]]] = ContextVar("event_buffer", default=[])


def new_trace_id() -> str:
    return str(uuid.uuid4())[:8]


def bind_request_context(*, trace_id: str, user_id: str, thread_id: str) -> None:
    _trace_id_var.set(trace_id)
    _user_id_var.set(user_id)
    _thread_id_var.set(thread_id)


def clear_request_context() -> None:
    _trace_id_var.set("")
    _user_id_var.set("")
    _thread_id_var.set("")
    _event_buffer_var.set([])


def current_context() -> dict[str, str]:
    return {
        "trace_id": _trace_id_var.get(),
        "user_id": _user_id_var.get(),
        "thread_id": _thread_id_var.get(),
    }


def reset_event_buffer() -> None:
    _event_buffer_var.set([])


def consume_event_buffer() -> list[dict[str, Any]]:
    events = list(_event_buffer_var.get())
    _event_buffer_var.set([])
    return events


def log_turn(
    trace_id: str,
    *,
    user_id: str,
    intent: str,
    outcome: str,
    sql_attempts: int = 0,
    trio_ids: list[str] | None = None,
    error: str | None = None,
    latency_ms: float | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "trace_id": trace_id,
        "user_id": user_id,
        "intent": intent,
        "outcome": outcome,
        "sql_attempts": sql_attempts,
        "retrieved_trio_ids": trio_ids or [],
    }
    if error:
        payload["error"] = error[:500]
    if latency_ms is not None:
        payload["latency_ms"] = round(latency_ms, 2)
    if extra:
        payload.update(extra)
    log.info("agent_turn", **payload)


def log_event(event: str, **fields: Any) -> None:
    ctx = current_context()
    payload: dict[str, Any] = {
        "trace_id": ctx["trace_id"],
        "user_id": ctx["user_id"],
        "thread_id": ctx["thread_id"],
    }
    payload.update(fields)
    events = list(_event_buffer_var.get())
    events.append({"event": event, "payload": payload})
    _event_buffer_var.set(events)
    log.info(event, **payload)
