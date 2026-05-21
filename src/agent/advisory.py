"""LLM planner + non-SQL answers; SQL path continues in runner → Deep Agent."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.runtime import Runtime

from src.agent import nodes
from src.agent.context import AgentContext
from src.agent.persona import load_persona_block
from src.agent.planner import TurnPlan, plan_turn
from src.agent.rag_context import build_rag_context
from src.agent.state import AgentState
from src.llm import invoke_with_retry
from src.safety.intent import classify_intent
from src.safety.pii import filter_report_output
from src.user_prefs import load_prefs
from src.settings import MANAGER_ID


def _base_state(
    *,
    question: str,
    trace_id: str,
    user_id: str,
    thread_id: str,
    plan: TurnPlan,
    graph: Any | None = None,
    graph_config: dict | None = None,
) -> AgentState:
    state: AgentState = {
        "messages": [HumanMessage(content=question)],
        "question": question,
        "trace_id": trace_id,
        "user_id": user_id,
        "thread_id": thread_id,
        "intent": plan.intent,
        "sql_attempts": 0,
        "analysis_plan": plan.analysis,
        "requires_sql": plan.requires_sql,
    }
    if graph is not None:
        state["_graph"] = graph
    if graph_config is not None:
        state["_graph_config"] = graph_config
    return state


def run_planned_turn(
    question: str,
    *,
    trace_id: str,
    user_id: str,
    thread_id: str = "",
    graph: Any | None = None,
    graph_config: dict | None = None,
) -> tuple[dict | None, TurnPlan | None]:
    """
    Planner decides route and RAG flags.

    Returns (result, plan). result set → done; result None + plan → Deep Agent (SQL).
    """
    safety = classify_intent(question)
    if safety in ("reject", "destructive_confirm", "destructive_preview"):
        state = _base_state(
            question=question,
            trace_id=trace_id,
            user_id=user_id,
            thread_id=thread_id,
            plan=TurnPlan("advisory", False, False, False, "", safety),
            graph=graph,
            graph_config=graph_config,
        )
        out = nodes.reject_node({**state, "intent": safety})
        return _pack(out), None

    if safety == "session_recall":
        state = _base_state(
            question=question,
            trace_id=trace_id,
            user_id=user_id,
            thread_id=thread_id,
            plan=TurnPlan("advisory", False, False, False, "", "session_recall"),
            graph=graph,
            graph_config=graph_config,
        )
        out = nodes.session_recall_node(state)
        return _pack(out), None

    runtime = Runtime(context=AgentContext(user_id=user_id))
    mem_state: AgentState = {
        "messages": [HumanMessage(content=question)],
        "question": question,
        "user_id": user_id,
    }
    mem_state = nodes.load_user_memory(mem_state, runtime)
    user_memory = mem_state.get("user_memories", "")

    plan = plan_turn(question, user_memory=user_memory)
    state = _base_state(
        question=question,
        trace_id=trace_id,
        user_id=user_id,
        thread_id=thread_id,
        plan=plan,
        graph=graph,
        graph_config=graph_config,
    )

    if plan.route == "schema":
        out = nodes.schema_node(state)
        nodes.persist_user_memory(state, runtime)
        return _pack(out), plan

    if plan.route == "advisory" or not plan.requires_sql:
        rag_block, trio_ids = build_rag_context(question, plan)
        if trio_ids:
            state["trio_ids"] = trio_ids
        state = {**state, **_answer_planned(state, plan, rag_block, user_memory)}
        nodes.persist_user_memory(state, runtime)
        return _pack(state), plan

    nodes.persist_user_memory(state, runtime)
    return None, plan


def _answer_planned(
    state: AgentState, plan: TurnPlan, rag_block: str, user_memory: str
) -> AgentState:
    question = state.get("question", "")
    prefs = load_prefs(state.get("user_id", MANAGER_ID))
    fmt = prefs.get("output_format", "table")

    from src.safety.intent import is_retail_analytics_question

    if not is_retail_analytics_question(question):
        msg = (
            "That question is outside what I can answer. "
            "I only support retail analytics on `bigquery-public-data.thelook_ecommerce` "
            "(revenue, orders, products, customers, schema). "
            "Ask a data question — e.g. monthly revenue, top products, or type `/schema`."
        )
        return {
            "report": msg,
            "outcome": "reject",
            "intent": "reject",
            "messages": [AIMessage(content=msg)],
        }

    system = f"""You are a retail analytics advisor for executives.
{load_persona_block()}

User format preference: {fmt}
{user_memory}

The planner decided this question does NOT need a live BigQuery query (ROUTE: {plan.route}).

Planner analysis:
{plan.analysis}

Write a helpful answer: headline, bullets, short insight, 2-3 next steps.
If a data question would help next, suggest one concrete example tied to orders/products/customers.
Never invent statistics, survey percentages, or revenue numbers — only use retrieved context below.
If the question is not about retail data, refuse briefly and redirect.
No methodology appendix or SQL.
"""
    user_parts = [f"Question: {question}"]
    if rag_block:
        user_parts.append(rag_block)

    raw = invoke_with_retry(
        [SystemMessage(content=system), HumanMessage(content="\n\n".join(user_parts))]
    )
    report = filter_report_output(raw)
    outcome = "conversational" if plan.intent == "conversational" else "analytic"
    return {
        "report": report,
        "outcome": outcome,
        "messages": [AIMessage(content=report)],
    }


def _pack(state: AgentState) -> dict:
    return {
        "report": state.get("report") or "",
        "outcome": state.get("outcome", "analytic"),
        "messages": state.get("messages") or [],
        "intent": state.get("intent", "analytic"),
        "sql_attempts": 0,
        "trio_ids": state.get("trio_ids"),
        "chart_path": "",
    }
