from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    question: str
    trace_id: str
    user_id: str
    thread_id: str
    intent: str
    _graph: object
    _graph_config: dict
    trio_ids: list
    sql_attempts: int
    chart_path: str
    report: str
    outcome: str
    user_memories: str
    analysis_plan: str
    requires_sql: bool
