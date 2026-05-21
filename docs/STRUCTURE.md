# Project structure

```
main/
├── AGENTS.md              # Deep Agent system prompt (always loaded)
├── skills/                # Agent skills (SQL, PII, reports, schema)
├── config/                # persona, schema hints, LLM defaults, Vertex metadata templates
├── data/                  # golden_trios.json, user_prefs.json (+ .cache/ generated)
├── eval/                  # questions.yaml for regression
├── docs/
│   ├── SETUP.md           # Full install & GCP guide
│   ├── ARCHITECTURE.md    # HLD, Mermaid diagram, requirements mapping
│   └── STRUCTURE.md       # This file
│
├── src/
│   ├── manage.py          # `retail` CLI (chat, api, eval, sync, learn, docker)
│   ├── cli.py             # Interactive chat REPL
│   ├── llm.py             # Gemini / OpenRouter / Ollama
│   ├── settings.py        # .env configuration
│   │
│   ├── agent/             # Orchestration
│   │   ├── runner.py      # Entry: planner → advisory OR Deep Agent
│   │   ├── planner.py     # LLM routing + RAG flags
│   │   ├── advisory.py    # Non-SQL answers
│   │   ├── deep_agent.py  # ReAct + BigQuery tools
│   │   ├── middleware.py  # PII + SQL retry cap
│   │   ├── nodes.py       # Schema / reject / memory hooks
│   │   └── memory.py      # LangGraph checkpointer + store
│   │
│   ├── tools/             # BigQuery
│   │   ├── bq_runner.py   # Low-level BQ client
│   │   ├── bq_tool.py     # Schema + execute + format
│   │   └── sql_tools.py   # LangChain tools for Deep Agent
│   │
│   ├── golden_bucket/     # RAG (trios + past interactions)
│   │   ├── retriever.py   # gcs | vertex (file cache fallback)
│   │   ├── indexer.py     # Build embedding index
│   │   ├── interactions.py
│   │   └── vertex*.py     # Vertex Vector Search
│   │
│   ├── api/               # FastAPI (HTTP for UI / Docker / integrations)
│   ├── storage/           # Postgres/SQLite: traces, reports, threads
│   ├── safety/            # Intent + PII
│   ├── resilience/        # SQL retry classification
│   ├── ops/               # Learning loop (eval → sync → Vertex)
│   └── observability/     # LangSmith + structlog
│
├── scripts/               # Thin CLIs (call into src/)
│   ├── golden_bucket_sync.py
│   ├── interactions_sync.py
│   ├── run_eval.py
│   ├── ops_learn.py
│   ├── deploy_vertex_search.py
│   └── docker-entrypoint.sh
│
├── tests/
├── alembic/               # Postgres migrations (Docker / prod)
├── docker-compose.yml
└── pyproject.toml         # `retail` entry point
```

## Runtime modes

| Mode | Use |
|------|-----|
| **Vertex (default)** | `.env`: `GOLDEN_BUCKET_MODE=vertex`, `INTERACTIONS_SEARCH_MODE=vertex`, GCP + `retail sync golden` → `retail chat` or `retail api` |
| **Docker** | After §5–7 in SETUP.md: `retail docker up -d --build` (Postgres + API + worker) |

## Optional (not required for core agent)

- `src/api/` — only if you need HTTP, not for terminal-only use
- `src/ops/` + `worker` — continuous learning in production
- `scripts/deploy_vertex_search.py` — first-time Vertex index create
- `config/vertex/*.json` — Vertex index metadata for deploy scripts

## Entry points (pick one)

```bash
retail chat              # recommended
python -m src.manage chat
python -m src.cli
```
