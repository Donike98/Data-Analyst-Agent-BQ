#!/bin/sh
set -e
export PYTHONPATH=/app

if [ "${RUN_MIGRATIONS_ON_STARTUP:-true}" = "true" ]; then
  echo "Running Alembic migrations..."
  python -m alembic upgrade head
fi

exec uvicorn src.api.app:app --host 0.0.0.0 --port 8000
