from dataclasses import dataclass
from typing import Any


@dataclass
class Trio:
    id: str
    question: str
    sql: str
    report: str

    def to_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "question": self.question,
            "sql": self.sql,
            "report": self.report,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Trio":
        return cls(
            id=data["id"],
            question=data["question"],
            sql=data["sql"],
            report=data["report"],
        )
