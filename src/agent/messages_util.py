"""Conversation helpers for planner nodes."""

from langchain_core.messages import BaseMessage, HumanMessage


def latest_question(state: dict) -> str:
    if state.get("question"):
        return str(state["question"])
    messages: list[BaseMessage] = state.get("messages") or []
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            return str(msg.content)
        if isinstance(msg, dict) and msg.get("role") == "user":
            return str(msg.get("content", ""))
    return ""
