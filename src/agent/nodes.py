"""Memory, schema, and reject helpers for the planner layer."""

from functools import lru_cache

from langchain_core.messages import AIMessage
from langgraph.runtime import Runtime

from src.agent.context import AgentContext
from src.agent.long_term_memory import (
    load_user_memory_for_prompt,
    persist_user_memory as save_user_memory_to_backends,
)
from src.agent.messages_util import latest_question
from src.agent.state import AgentState
from src.safety.messages import REJECT_MESSAGE
from src.tools.bq_tool import BigQueryTool
from src.user_prefs import detect_pref_update, save_pref


@lru_cache(maxsize=1)
def _bq() -> BigQueryTool:
    return BigQueryTool()


def load_user_memory(state: AgentState, runtime: Runtime[AgentContext]) -> AgentState:
    user_id = runtime.context.user_id
    question = latest_question(state)
    block = load_user_memory_for_prompt(runtime.store, user_id, question)
    return {"user_memories": block, "user_id": user_id}


def persist_user_memory(state: AgentState, runtime: Runtime[AgentContext]) -> AgentState:
    user_id = runtime.context.user_id
    question = latest_question(state)
    pref = detect_pref_update(question)
    pref_text = f"{pref[0]}={pref[1]}" if pref else None
    save_user_memory_to_backends(runtime.store, user_id=user_id, pref_text=pref_text)
    return {}


def session_recall_node(state: AgentState) -> AgentState:
    from src.agent.session_history import format_session_recall, load_thread_turns

    thread_id = state.get("thread_id") or ""
    user_id = state.get("user_id") or ""
    graph = state.get("_graph")
    graph_config = state.get("_graph_config")
    turns = load_thread_turns(
        thread_id,
        user_id,
        limit=8,
        graph=graph,
        graph_config=graph_config,
    )
    question = state.get("question", "")
    focus_prev = "previous" in question.lower() and len(turns) >= 2
    report = format_session_recall(
        turns, thread_id=thread_id, focus_previous=focus_prev
    )
    return {
        "report": report,
        "outcome": "session_recall",
        "intent": "session_recall",
        "messages": [AIMessage(content=report)],
    }


def reject_node(state: AgentState) -> AgentState:
    intent = state.get("intent", "reject")
    return {
        "report": REJECT_MESSAGE,
        "outcome": intent,
        "intent": intent,
        "messages": [AIMessage(content=REJECT_MESSAGE)],
    }


def schema_node(state: AgentState) -> AgentState:
    try:
        text = _bq().format_schema_markdown()
        return {"report": text, "outcome": "schema", "messages": [AIMessage(content=text)]}
    except Exception as e:
        msg = f"Could not load schema: {e}"
        return {"report": msg, "outcome": "error", "messages": [AIMessage(content=msg)]}
