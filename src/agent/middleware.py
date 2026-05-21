from __future__ import annotations

import re
from typing import Any

from langchain.agents.middleware import AgentMiddleware, PIIMiddleware, hook_config, wrap_tool_call
from langchain.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.runtime import Runtime
from langgraph.types import Command

from src.observability import log_event
from src.resilience.sql_retry import (
    SQL_TOOL_NAME,
    augment_sql_tool_result,
    parse_sql_tool_result,
)
from src.settings import MAX_SQL_ATTEMPTS
from src.safety.intent import classify_intent
from src.safety.messages import MIDDLEWARE_REJECT_MESSAGE
from src.safety.pii import filter_report_output

PHONE_RE = re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")


def phone_detector(text: str):
    from langchain.agents.middleware.pii import PIIMatch

    matches = []
    for match in PHONE_RE.finditer(text):
        matches.append(PIIMatch(match=match.group(0), start=match.start(), end=match.end()))
    return matches


def _latest_user_text(state: dict[str, Any]) -> str:
    messages = state.get("messages") or []
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            return str(message.content)
        if getattr(message, "type", "") == "human":
            return str(getattr(message, "content", ""))
    return ""


class RetailInputGuardrailMiddleware(AgentMiddleware):
    """Block unsafe or out-of-scope requests before the agent runs."""

    @hook_config(can_jump_to=["end"])
    def before_agent(self, state, runtime: Runtime) -> dict[str, Any] | None:
        question = _latest_user_text(state)
        intent = classify_intent(question)

        if intent in ("reject", "destructive_confirm", "destructive_preview"):
            log_event("middleware_blocked_input", reason=intent, question=question[:200])
            return {
                "messages": [AIMessage(content=MIDDLEWARE_REJECT_MESSAGE)],
                "jump_to": "end",
            }

        return None


class RetailOutputGuardrailMiddleware(AgentMiddleware):
    """Apply final response filtering before returning to the user."""

    @hook_config(can_jump_to=["end"])
    def after_agent(self, state, runtime: Runtime) -> dict[str, Any] | None:
        messages = state.get("messages") or []
        if not messages:
            return None

        last = messages[-1]
        if not isinstance(last, AIMessage):
            return None

        filtered = filter_report_output(str(last.content))
        if filtered != str(last.content):
            log_event("middleware_filtered_output", reason="pii_output")
            return {"messages": [AIMessage(content=filtered)], "jump_to": "end"}

        return None


@wrap_tool_call(name="RetailSqlRetryMiddleware")
def retail_sql_retry(request, handler):
    """Bound execute_sql_query attempts and attach classified retry hints."""
    if request.tool_call.get("name") != SQL_TOOL_NAME:
        return handler(request)

    state = request.state if isinstance(request.state, dict) else {}
    prior = int(state.get("sql_attempts") or 0)
    attempt = prior + 1

    if attempt > MAX_SQL_ATTEMPTS:
        from src.resilience.sql_retry import retry_message_for_user

        msg = retry_message_for_user(MAX_SQL_ATTEMPTS, "Maximum SQL attempts reached.")
        log_event("sql_retry_cap", attempt=attempt, max_attempts=MAX_SQL_ATTEMPTS)
        content = f"SQL_RETRY_EXHAUSTED: {msg}"
        return Command(
            update={
                "sql_attempts": attempt,
                "messages": [
                    ToolMessage(content=content, tool_call_id=request.tool_call["id"])
                ],
            }
        )

    result = handler(request)
    content = str(getattr(result, "content", result))
    kind, _ = parse_sql_tool_result(content)
    augmented = augment_sql_tool_result(
        content, attempt=attempt, max_attempts=MAX_SQL_ATTEMPTS
    )
    log_event(
        "sql_tool_attempt",
        attempt=attempt,
        max_attempts=MAX_SQL_ATTEMPTS,
        failure_kind=kind,
        exhausted=augmented.startswith("SQL_RETRY_EXHAUSTED:"),
    )
    tool_msg = ToolMessage(
        content=augmented,
        tool_call_id=request.tool_call["id"],
        status="error" if kind not in ("success", "blocked") else "success",
    )
    return Command(update={"sql_attempts": attempt, "messages": [tool_msg]})


def build_retail_guardrails() -> list[AgentMiddleware]:
    return [
        retail_sql_retry,
        RetailInputGuardrailMiddleware(),
        PIIMiddleware("email", strategy="redact", apply_to_input=True, apply_to_output=True, apply_to_tool_results=True),
        PIIMiddleware(
            "phone",
            detector=phone_detector,
            strategy="redact",
            apply_to_input=True,
            apply_to_output=True,
            apply_to_tool_results=True,
        ),
        RetailOutputGuardrailMiddleware(),
    ]
