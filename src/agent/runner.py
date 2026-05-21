import re
import time
import uuid

from langchain_core.messages import HumanMessage

from src.agent.context import AgentContext
from src.agent.advisory import run_planned_turn
from src.agent.rag_context import build_rag_context
from src.agent.deep_agent import create_retail_deep_agent
from src.agent.memory import bootstrap_store_from_disk, get_store
from src.observability import (
    bind_request_context,
    clear_request_context,
    consume_event_buffer,
    log_event,
    log_turn,
    new_trace_id,
    reset_event_buffer,
)
from src.observability.langsmith_setup import configure_langsmith, run_config_extras
from src.resilience.sql_recovery import recover_from_golden_trio, recover_sql_from_model_text
from src.resilience.sql_retry import count_sql_attempts, messages_have_sql_retry_exhausted
from src.safety.intent import classify_intent
from src.llm import QuotaExceededError, format_api_error, is_quota_error
from src.settings import LLM_PROVIDER, MANAGER_ID, MEMORY_LONG_TERM_MODE

ENGINE = "deep_agent"


def _persist_trace(
    *,
    trace_id: str,
    user_id: str,
    thread_id: str,
    question: str,
    answer: str,
    intent: str,
    outcome: str,
    latency_ms: float,
    events: list,
    trio_ids: list | None = None,
) -> None:
    try:
        from src.storage.repository import persist_turn_trace

        persist_turn_trace(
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
    except Exception as exc:
        from src.observability import log_event

        log_event(
            "trace_persist_failed",
            trace_id=trace_id,
            user_id=user_id,
            error=str(exc)[:300],
        )


def _extract_answer(result: dict) -> str:
    if result.get("report"):
        return str(result["report"])
    messages = result.get("messages") or []
    if not messages:
        return "No response generated."
    last = messages[-1]
    if hasattr(last, "content"):
        return str(last.content)
    if isinstance(last, dict):
        return str(last.get("content", last))
    return str(last)


def _build_sql_user_message(question: str, plan, rag_block: str) -> str:
    if not rag_block:
        return f"Planner analysis:\n{plan.analysis}\n\nUser question: {question}"
    return (
        f"{rag_block}\n\n---\n"
        f"Planner analysis:\n{plan.analysis}\n\n"
        f"User question: {question}"
    )


class AgentRunner:
    """LLM planner → advisory answer OR Deep Agent (ReAct + BigQuery)."""

    def __init__(self, *, thread_id: str | None = None) -> None:
        configure_langsmith()
        self.store = get_store()
        self.agent = create_retail_deep_agent()
        self.thread_id = thread_id or f"{MANAGER_ID}-{uuid.uuid4().hex[:8]}"
        self.last_chart_path: str | None = None
        if MEMORY_LONG_TERM_MODE != "vertex_memory_bank":
            bootstrap_store_from_disk(self.store, MANAGER_ID)

    @property
    def engine_label(self) -> str:
        return f"Deep Agent / ReAct ({LLM_PROVIDER})"

    def new_thread(self) -> str:
        self.thread_id = f"{MANAGER_ID}-{uuid.uuid4().hex[:8]}"
        return self.thread_id

    def invoke_config(
        self,
        *,
        trace_id: str = "",
        user_id: str = "",
        question: str = "",
    ) -> dict:
        cfg: dict = {"configurable": {"thread_id": self.thread_id}}
        cfg.update(
            run_config_extras(
                trace_id=trace_id,
                user_id=user_id,
                thread_id=self.thread_id,
                question=question,
                engine=ENGINE,
            )
        )
        return cfg

    def run(self, question: str, *, user_id: str | None = None) -> str:
        return self.run_detailed(question, user_id=user_id)["answer"]

    def run_detailed(self, question: str, *, user_id: str | None = None) -> dict:
        start = time.time()
        trace_id = new_trace_id()
        uid = user_id or MANAGER_ID
        intent = classify_intent(question)
        if MEMORY_LONG_TERM_MODE != "vertex_memory_bank":
            bootstrap_store_from_disk(self.store, uid)
        bind_request_context(trace_id=trace_id, user_id=uid, thread_id=self.thread_id)
        reset_event_buffer()

        context = AgentContext(user_id=uid)
        invoke_cfg = self.invoke_config(
            trace_id=trace_id, user_id=uid, question=question
        )
        turn_plan = None
        try:
            planned, turn_plan = run_planned_turn(
                question,
                trace_id=trace_id,
                user_id=uid,
                thread_id=self.thread_id,
                graph=self.agent,
                graph_config=invoke_cfg,
            )
            if planned is not None:
                result = planned
                intent = str(result.get("intent") or intent)
            elif turn_plan is not None:
                rag_block, trio_ids = build_rag_context(question, turn_plan)
                log_event(
                    "planner_decision",
                    route=turn_plan.route,
                    use_golden=turn_plan.use_golden,
                    use_past_interactions=turn_plan.use_past_interactions,
                    requires_sql=turn_plan.requires_sql,
                    prefetched_rag=bool(rag_block),
                )
                result = self.agent.invoke(
                    {
                        "messages": [
                            HumanMessage(
                                content=_build_sql_user_message(
                                    question, turn_plan, rag_block
                                )
                            )
                        ]
                    },
                    invoke_cfg,
                    context=context,
                )
                if trio_ids:
                    result = {**result, "trio_ids": trio_ids}
                intent = turn_plan.intent
            else:
                raise RuntimeError("Planner returned no result and no plan")
        except Exception as e:
            log_turn(
                trace_id,
                user_id=uid,
                intent=intent,
                outcome="failed",
                sql_attempts=0,
                error=str(e),
                latency_ms=(time.time() - start) * 1000,
                extra={"thread_id": self.thread_id, "engine": ENGINE},
            )
            if is_quota_error(str(e)):
                clear_request_context()
                raise QuotaExceededError(format_api_error(e)) from e
            clear_request_context()
            raise

        answer = _extract_answer(result)
        messages = result.get("messages") or []
        sql_attempts = int(result.get("sql_attempts") or 0) or count_sql_attempts(messages)
        exhausted = messages_have_sql_retry_exhausted(messages)

        needs_sql = turn_plan is not None and turn_plan.requires_sql
        needs_metrics = intent == "analytics" or (
            classify_intent(question) == "analytics"
        )
        recovered = None
        if sql_attempts == 0:
            recovered = recover_sql_from_model_text(answer)
            if not recovered and (needs_sql or needs_metrics):
                recovered = recover_from_golden_trio(question)
        if recovered:
            answer = recovered
            outcome = "recovered"
            sql_attempts = 1
        elif needs_sql and sql_attempts == 0:
            provider_hint = (
                " Set `LLM_PROVIDER=gemini` and `GEMINI_API_KEY` in `.env` — "
                "Ollama often prints SQL instead of running tools."
                if LLM_PROVIDER.lower() == "ollama"
                else ""
            )
            answer = (
                "No BigQuery report was produced: the model answered with text/SQL "
                f"but never called `execute_sql_query` (0 tool runs).{provider_hint}\n\n"
                f"Truncated model output:\n{answer[:800]}"
            )
            outcome = "degraded"
        else:
            outcome = result.get("outcome") or "success"
            if exhausted or "SQL_RETRY_EXHAUSTED" in answer:
                outcome = "sql_retry_exhausted"
            elif intent in ("reject", "pii_blocked"):
                outcome = intent

        latency_ms = (time.time() - start) * 1000
        trio_ids = result.get("trio_ids")
        log_turn(
            trace_id,
            user_id=uid,
            intent=intent,
            outcome=outcome,
            sql_attempts=sql_attempts,
            trio_ids=trio_ids,
            latency_ms=latency_ms,
            extra={"thread_id": self.thread_id, "engine": ENGINE},
        )
        events = consume_event_buffer()
        _persist_trace(
            trace_id=trace_id,
            user_id=uid,
            thread_id=self.thread_id,
            question=question,
            answer=answer,
            intent=intent,
            outcome=outcome,
            latency_ms=latency_ms,
            events=events,
            trio_ids=trio_ids,
        )
        chart_path = result.get("chart_path") or None
        if not chart_path and "**Chart:**" in answer:
            m = re.search(r"\*\*Chart:\*\* `([^`]+)`", answer)
            if m:
                chart_path = m.group(1)
        if chart_path:
            self.last_chart_path = chart_path
        clear_request_context()
        return {
            "answer": answer,
            "trace_id": trace_id,
            "thread_id": self.thread_id,
            "intent": intent,
            "outcome": outcome,
            "latency_ms": round(latency_ms, 2),
            "events": events,
            "trio_ids": result.get("trio_ids"),
            "chart_path": chart_path,
        }
