from dataclasses import dataclass


@dataclass
class AgentContext:
    """Per-invocation context passed to LangGraph (user identity for long-term memory)."""

    user_id: str
