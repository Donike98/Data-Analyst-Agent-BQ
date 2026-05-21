# Setup — Retail Data Analysis Agent

Complete guide: local dev, production Docker, GCP, LLM, Golden Bucket, memory, observability, and ops.

---

## 1. Prerequisites

| Requirement | Notes |
|-------------|--------|
| Python 3.11+ | `python -m venv .venv` |
| `pip install -r requirements.txt` | Includes LangChain, Deep Agents, BigQuery |
| GCP account | BigQuery read on `bigquery-public-data.thelook_ecommerce` |
| `gcloud auth application-default login` | Or `GOOGLE_APPLICATION_CREDENTIALS` for service account |
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/apikey) — chat (optional) + **embeddings** (required for semantic search) |

---

## 2. Quick start (local)

```bash
cd Research-opsfl
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .          # optional: `retail` command on PATH

cp .env.example .env
# Edit .env: GEMINI_API_KEY, BQ_PROJECT_ID

gcloud auth application-default login

retail chat
# or: python -m src.cli
```

**In chat:** `/schema` · `/new` · `/thread` · `/quit`

### Runbook (`retail` or `python -m src.manage`)

| Command | Action |
|---------|--------|
| `retail chat` | Interactive agent |
| `retail api --reload` | API http://127.0.0.1:8000 |
| `retail eval` / `--demo` / `--live` | QA regression |
| `retail test -q` | Pytest |
| `retail migrate` | Alembic upgrade head |
| `retail sync golden` | Index + GCS (+ `--local-only`) |
| `retail sync interactions` | Past traces index |
| `retail learn status` / `learn run` | Ops loop |
| `retail docker up -d --build` | Compose |
| `retail costs stop` | Stop Vertex/Docker billing (dev) |

Say *"I prefer tables"* once — stored in long-term memory for future sessions.

---

## 3. Environment variables

Copy `.env.example` → `.env` (one file for local + Docker; see commented overrides at bottom).

### Core

| Variable | Default | Description |
|----------|---------|-------------|
| `GEMINI_API_KEY` | — | AI Studio key (embeddings; chat if `LLM_PROVIDER=gemini`) |
| `LLM_PROVIDER` | `gemini` | `gemini` \| `openrouter` \| `ollama` |
| `GEMINI_MODEL` | `gemini-2.0-flash-lite` | Chat model |
| `GEMINI_FALLBACK_MODEL` | `gemini-2.5-flash` | Fallback on errors |
| `BQ_PROJECT_ID` | — | GCP project for BigQuery billing |
| `MANAGER_ID` | `manager_a` | User id for prefs and reports |
| `MAX_SQL_ATTEMPTS` | `3` | Max `execute_sql_query` per question |

### LLM alternatives (when Gemini returns 429)

**OpenRouter** — [openrouter.ai](https://openrouter.ai/) keys:

```env
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_MODEL=amazon/nova-2-lite-v1:free
GEMINI_API_KEY=...   # still required for embeddings
```

**Ollama** — local:

```bash
ollama pull llama3.2 && ollama serve
```

```env
LLM_PROVIDER=ollama
OLLAMA_MODEL=llama3.2
OLLAMA_BASE_URL=http://localhost:11434
GEMINI_API_KEY=...   # still required for embeddings
```

Optional defaults: `config/llm.yaml` (overridden by `.env`).

| Component | Provider |
|-----------|----------|
| Chat (Deep Agent) | `LLM_PROVIDER` |
| Embeddings (golden / interactions) | Gemini `GEMINI_API_KEY` |
| BigQuery | GCP ADC |

---

## 4. API (local)

```bash
uvicorn src.api.app:app --host 127.0.0.1 --port 8000
```

| Endpoint | Method |
|----------|--------|
| `/v1/chat/query` | POST — ask a question |
| `/v1/chat/session/{thread_id}` | GET |
| `/v1/reports/save` | POST |
| `/v1/reports/delete-preview` | POST |
| `/v1/reports/delete-confirm` | POST |
| `/v1/health` | GET |

Header: `X-User-Id: manager_a` (isolates report ownership).

```bash
curl -X POST http://127.0.0.1:8000/v1/chat/query \
  -H "Content-Type: application/json" \
  -H "X-User-Id: manager_a" \
  -d '{"question": "What was monthly revenue in 2023?"}'
```

---

## 5. BigQuery

- Dataset: `bigquery-public-data.thelook_ecommerce`
- Tables: `orders`, `order_items`, `products`, `users`
- Read-only `SELECT` only; PII masked in answers

```bash
gcloud auth application-default login
# or
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/sa.json
```

Set `BQ_PROJECT_ID` to your billing project.

---

## 6. Agent memory

| Layer | Config | Purpose |
|-------|--------|---------|
| Short-term | `MEMORY_CHECKPOINTER=sqlite` (default) | Multi-turn thread via `thread_id` |
| Short-term (prod) | `MEMORY_CHECKPOINTER=postgres` + `MEMORY_DB_URI` | Shared sessions in Docker |
| Long-term | `MEMORY_LONG_TERM_MODE=vertex_memory_bank` | User prefs across threads |
| Long-term (alt) | `MEMORY_LONG_TERM_MODE=postgres` | LangGraph PostgresStore |

SQLite path: default under project `data/`. Postgres example:

```env
MEMORY_CHECKPOINTER=postgres
MEMORY_DB_URI=postgresql://postgres:postgres@localhost:5432/retail_agent
```

**Vertex Memory Bank** (optional):

```bash
python scripts/setup_vertex_memory_bank.py --create
# Copy VERTEX_AGENT_ENGINE_NAME into .env
```

---

## 7. Golden Bucket (RAG)

Analyst trios (`data/golden_trios.json`) + optional past Q&A from `trace_runs`.

| `GOLDEN_BUCKET_MODE` | Behavior |
|----------------------|----------|
| `local` | File cache `data/.cache/trios_index.json` |
| `gcs` | Download index from GCS bucket |
| `vertex` | Vertex Vector Search (live) — **recommended** |

Embeddings for RAG are built by `golden_bucket_sync.py` → `trios_index.json` + `trios_vertex.jsonl` (not stored in Postgres).

| `INTERACTIONS_SEARCH_MODE` | Behavior |
|----------------------------|----------|
| `local` | `data/.cache/interactions_index.json` |
| `gcs` | Cache from GCS after sync |
| `vertex` | Vertex index for past interactions |

### Local / GCS workflow

```bash
# 1) Create bucket (once)
chmod +x scripts/setup_gcs_bucket.sh
./scripts/setup_gcs_bucket.sh YOUR_GCP_PROJECT

# .env
GCS_GOLDEN_BUCKET=YOUR_PROJECT-golden-bucket
GOLDEN_BUCKET_MODE=gcs
INTERACTIONS_SEARCH_MODE=gcs

# 2) Upload trios + build embeddings index
python scripts/golden_bucket_sync.py

# 3) Run some API/CLI questions (fills trace_runs), then:
python scripts/interactions_sync.py
```

GCS layout:

```
golden-bucket/trios/golden_trios.json
golden-bucket/trios/trios_index.json
golden-bucket/trios/trios_vertex.jsonl
golden-bucket/interactions/interactions_index.json
golden-bucket/interactions/interactions_vertex.jsonl
```

### Vertex Vector Search (optional)

1. [Vertex AI → Vector Search](https://console.cloud.google.com/vertex-ai/matching-engine/indexes)
2. Create index from `trios_vertex.jsonl` — dimensions **3072** (`gemini-embedding-001`)
3. Deploy to an index endpoint; repeat for `interactions_vertex.jsonl` (same endpoint, second deployed index)

```env
GOLDEN_BUCKET_MODE=vertex
VERTEX_AI_LOCATION=us-central1
VERTEX_INDEX_ENDPOINT=projects/.../locations/us-central1/indexEndpoints/...
VERTEX_DEPLOYED_INDEX_ID=retail_trios_deployed

INTERACTIONS_SEARCH_MODE=vertex
VERTEX_INTERACTIONS_INDEX_ENDPOINT=projects/.../indexEndpoints/...
VERTEX_INTERACTIONS_DEPLOYED_INDEX_ID=retail_interactions_deployed
```

**Cost note:** deployed Vertex endpoints incur hourly cost; use `gcs` mode for cheap dev.

Verify:

```bash
gcloud storage ls gs://YOUR_BUCKET/golden-bucket/ -r
```

---

## 8. Docker Compose (optional — last step)

Finish **§5–7** on the host first (`.env`, `golden_trios.json`, GCS sync, Vertex indexes deployed, local smoke test with `retail chat`). Docker only packages that setup; it does not create GCP resources.

**Before `docker compose up`:**

1. `.env` filled (Vertex endpoints, GCS bucket, `VERTEX_AGENT_ENGINE_NAME`, `GEMINI_API_KEY`, `BQ_PROJECT_ID`)
2. `python scripts/golden_bucket_sync.py` — artifacts on GCS
3. `cp your-sa.json secrets/gcp-sa.json`

```bash
docker compose up --build
# API http://127.0.0.1:8000/docs — migrations run on startup
```

Compose overrides: Postgres URIs, `GOLDEN_BUCKET_MODE=vertex`, `GOOGLE_APPLICATION_CREDENTIALS=/secrets/gcp-sa.json`, learning worker enabled. Optional: `docker compose --profile tools run --rm golden-sync` to rebuild index in-container.

---

## 9. LangSmith (observability)

```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_pt_...
LANGSMITH_PROJECT=retail-data-agent
# LANGSMITH_ENDPOINT=https://eu.api.smith.langchain.com
```

```bash
python scripts/langsmith_check.py
retail chat
# or: python -m src.cli   # traces → smith.langchain.com
```

Each turn logs `trace_id`, `sql_attempts`, `intent`, `outcome`, `latency_ms` (structlog + optional LangSmith).

---

## 10. Eval & continuous improvement

```bash
python scripts/run_eval.py              # offline: intent + SQL policy
python scripts/run_eval.py --live       # full agent (LLM + BQ)
pytest tests/ -q
```

Scenarios: `eval/questions.yaml` (sales, inventory, PII, destructive SQL).

**Ops / learning loop** (production):

```bash
retail learn status
retail learn run                              # eval gate + interactions sync
retail learn run --with-golden --force        # after editing golden_trios.json
retail learn run --force --with-golden --vertex-deploy
```

CLI (no install): `python -m src.manage <command>` — same as `retail` after `pip install -e .`

Worker env (Docker `worker` service):

```env
LEARNING_WORKER_ENABLED=true
LEARNING_SYNC_INTERVAL_HOURS=24
LEARNING_MIN_NEW_TRACES=3
OPS_API_KEY=change-me-in-production
```

---

## 11. Example questions

- What was monthly revenue in 2023?
- Which product categories drive the most revenue?
- Top 10 customers by total spend (uses `user_id`, not PII)
- Show customer emails → **blocked / masked** (`[REDACTED]`)

---

## 12. Troubleshooting

| Issue | Fix |
|-------|-----|
| BigQuery permission | `gcloud auth application-default login`, set `BQ_PROJECT_ID` |
| Empty SQL results | Agent retries up to `MAX_SQL_ATTEMPTS`; broaden date filters |
| No golden hits | Run `golden_bucket_sync.py`; check `GOLDEN_BUCKET_MODE` |
| CLI shows no LangSmith | `LANGSMITH_TRACING=true` + valid API key |

---

## 13. Project layout

See **[docs/STRUCTURE.md](STRUCTURE.md)** for the full tree and what is optional vs core.

