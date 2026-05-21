from __future__ import annotations

from fastapi import Header

from src.settings import MANAGER_ID


def get_user_id(x_user_id: str | None = Header(default=None)) -> str:
    return x_user_id or MANAGER_ID
