from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from src.settings import APP_DB_URI


def is_postgres_uri(uri: str | None = None) -> bool:
    value = (uri or APP_DB_URI).lower()
    return value.startswith("postgresql") or value.startswith("postgres+")


class Base(DeclarativeBase):
    pass


connect_args = {"check_same_thread": False} if APP_DB_URI.startswith("sqlite") else {}
engine = create_engine(APP_DB_URI, future=True, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Dev SQLite bootstrap only; production uses Alembic migrations."""
    from src.storage import models  # noqa: F401

    if is_postgres_uri():
        return
    Base.metadata.create_all(bind=engine)


def ping_db() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(__import__("sqlalchemy").text("SELECT 1"))
        return True
    except Exception:
        return False
