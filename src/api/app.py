from __future__ import annotations

import subprocess
import sys

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from src.api.routes.chat import router as chat_router
from src.api.routes.ops import router as ops_router
from src.api.routes.reports import router as reports_router
from src.api.schemas import HealthResponse
from src.settings import GOLDEN_BUCKET_MODE, RUN_MIGRATIONS_ON_STARTUP
from src.storage.db import init_db, is_postgres_uri, ping_db

app = FastAPI(title="Retail Data Analysis Agent API", version="0.1.0")


def _run_migrations() -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=False,
    )


@app.on_event("startup")
def on_startup() -> None:
    from src.observability.langsmith_setup import configure_langsmith

    configure_langsmith()
    if RUN_MIGRATIONS_ON_STARTUP and is_postgres_uri():
        _run_migrations()
    else:
        init_db()


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/docs")


@app.get("/v1/health", response_model=HealthResponse)
def health() -> HealthResponse:
    db_ok = ping_db()
    status = "ok" if db_ok else "unhealthy"

    learning_loop = None
    if db_ok:
        try:
            from src.ops.status import get_learning_loop_status

            learning_loop = get_learning_loop_status()
        except Exception:
            learning_loop = {"error": "learning_status_unavailable"}

    return HealthResponse(
        status=status,
        database="ok" if db_ok else "error",
        redis="not_used",
        golden_bucket_mode=GOLDEN_BUCKET_MODE,
        learning_loop=learning_loop,
    )


app.include_router(chat_router)
app.include_router(reports_router)
app.include_router(ops_router)
