# Architecture — Retail Data Analysis Agent

Production-oriented high-level design for the retail analytics assistant, aligned to the implementation in this repository.

## Executive summary

This system is a guarded analytics assistant for retail managers. It converts natural-language business questions into safe BigQuery `SELECT` queries, enriches reasoning with analyst-curated "golden" examples and prior successful interactions, and returns manager-friendly answers without leaking PII.

The architecture is intentionally hybrid:

- BigQuery provides live facts.
- Golden Bucket retrieval provides analyst patterns and reporting style.
- Short-term and long-term memory personalize responses by user and thread.
- Persistence and observability make the system auditable.
- A learning loop promotes successful interactions back into retrieval indexes over time.

The result is a design that is more reliable than plain text-to-SQL and more maintainable than a monolithic prompt-only chatbot.

## System diagram

```mermaid
flowchart TD
    U["Manager / Executive User"]
    CLI["CLI Interface<br/>src/cli.py"]
    API["FastAPI Service<br/>src/api/app.py"]

    subgraph ORCH["Agent Orchestration"]
        RUN["AgentRunner<br/>src/agent/runner.py"]
        PLAN["Turn Planner<br/>src/agent/planner.py"]
        ADV["Advisory Route<br/>non-SQL answers"]
        DAG["Deep Agent / ReAct<br/>src/agent/deep_agent.py"]
        MW["Middleware & Guardrails<br/>PII, retry caps, safety hooks"]
    end

    subgraph TOOLS["Execution Tools"]
        SCHEMA["Schema Tool<br/>get_schema / list_tables"]
        GOLD["Golden Example Search<br/>search_golden_examples"]
        PAST["Past Interaction Search<br/>search_past_interactions"]
        SQL["SQL Execution Tool<br/>execute_sql_query"]
    end

    subgraph DATA["Operational Data Stores"]
        BQ["BigQuery<br/>thelook_ecommerce<br/>orders, order_items, products, users"]
        APPDB["App DB<br/>SQLite / Postgres<br/>threads, messages, reports,<br/>trace_runs, audit_events, ops jobs"]
        CP["LangGraph Checkpointer<br/>SQLite / Postgres"]
        PREF["User Preferences / Long-Term Memory<br/>user_prefs.json or Vertex Memory Bank"]
    end

    subgraph RAG["Golden Knowledge Layer"]
        TRIOS["Golden Trios Source<br/>data/golden_trios.json"]
        CACHE["Local Index Cache<br/>data/.cache/*.json"]
        GCS["GCS Golden Bucket<br/>trios + interactions artifacts"]
        VERTEX["Vertex AI Vector Search<br/>trios index + interactions index"]
    end

    subgraph OPS["Continuous Improvement"]
        EVAL["Offline Eval Gate<br/>scripts/run_eval.py"]
        SYNCI["Interactions Sync<br/>src/golden_bucket/interactions.py"]
        SYNCT["Golden Sync<br/>scripts/golden_bucket_sync.py"]
        DEPLOY["Vertex Deploy / Update<br/>src/ops/vertex_deploy.py"]
        JOBS["Ops Scheduler / Jobs API<br/>src/ops/* + /v1/ops/*"]
    end

    subgraph OBS["Observability & Governance"]
        LOGS["Structured Logs<br/>src/observability"]
        TRACE["Trace Artifacts<br/>trace_runs + trace_artifacts"]
        AUDIT["Audit Events<br/>saved reports, delete confirmations"]
        LS["LangSmith<br/>optional external tracing"]
    end

    U --> CLI
    U --> API
    CLI --> RUN
    API --> RUN

    RUN --> PLAN
    PLAN --> ADV
    PLAN --> DAG
    DAG --> MW
    MW --> SCHEMA
    MW --> GOLD
    MW --> PAST
    MW --> SQL

    SCHEMA --> BQ
    SQL --> BQ
    GOLD --> TRIOS
    GOLD --> CACHE
    GOLD --> GCS
    GOLD --> VERTEX
    PAST --> CACHE
    PAST --> GCS
    PAST --> VERTEX

    RUN --> APPDB
    RUN --> CP
    RUN --> PREF

    APPDB --> SYNCI
    TRIOS --> SYNCT
    SYNCI --> GCS
    SYNCT --> GCS
    GCS --> DEPLOY
    DEPLOY --> VERTEX
    EVAL --> JOBS
    SYNCI --> JOBS
    SYNCT --> JOBS
    DEPLOY --> JOBS

    RUN --> LOGS
    RUN --> TRACE
    RUN --> AUDIT
    RUN --> LS
```

## Core components

## 1. User access layer

Two entry points are supported:

- CLI via `src/cli.py` for interactive use and manual testing.
- HTTP API via `src/api/app.py` for UI integration, automation, and production hosting.

The API exposes:

- `/v1/chat/query` for standard analytics questions
- `/v1/chat/demo` for a reduced-path fallback
- `/v1/chat/session/{thread_id}` for thread history
- `/v1/reports/*` for saved report management
- `/v1/ops/*` for learning-loop status and manual trigger
- `/v1/health` for runtime health visibility

## 2. Agent orchestration layer

The orchestration entry point is `src/agent/runner.py`.

It is responsible for:

- creating a `trace_id`
- loading per-user context
- classifying intent
- invoking the planner
- deciding whether to take an advisory path or SQL path
- persisting traces and events
- recovering gracefully from malformed model outputs

This layer keeps the end-to-end user flow stable even when individual components fail or degrade.

### Planner

The planner in `src/agent/planner.py` decides:

- whether the request needs live SQL
- whether golden examples should be loaded
- whether past interactions should be loaded
- whether the request is advisory, schema-focused, or analytical

This prevents unnecessary BigQuery usage and reduces cost on non-SQL questions.

### Deep Agent

The execution agent in `src/agent/deep_agent.py` uses a ReAct-style loop with a restricted toolset:

- `list_tables`
- `get_schema`
- `search_golden_examples`
- `search_past_interactions`
- `execute_sql_query`

Because only these tools are exposed, the agent cannot mutate infrastructure or the warehouse.

## 3. Query and retrieval tools

The main tool surface lives in `src/tools/sql_tools.py`.

### BigQuery access

BigQuery is the source of truth for live retail facts:

- dataset: `bigquery-public-data.thelook_ecommerce`
- tables: `orders`, `order_items`, `products`, `users`

Execution is read-only by design. SQL is sanitized before execution and results are masked before the LLM sees them.

### Golden examples retrieval

Golden examples are analyst-authored trios:

- question
- SQL
- analyst report

The retrieval engine in `src/golden_bucket/retriever.py` supports `gcs` and `vertex` modes:

- `gcs`: pull artifacts from the Golden Bucket in Google Cloud Storage
- `vertex`: retrieve nearest neighbors from Vertex AI Vector Search

This provides pattern grounding for business questions that plain text-to-SQL often mishandles.

### Past interactions retrieval

The system also learns from its own successful history. Successful turns in `trace_runs` are embedded and indexed by `src/golden_bucket/interactions.py`.

This gives the agent:

- style continuity
- higher-quality follow-up handling
- reuse of successful analytical framing

## 4. Persistence and memory

### Application database

The application DB stores operational state. The schema in `src/storage/models.py` includes:

- `users`
- `threads`
- `messages`
- `reports`
- `report_artifacts`
- `trace_runs`
- `trace_artifacts`
- `audit_events`
- `ops_job_runs`
- `delete_confirmations`

This separation is important:

- BigQuery stores retail business data.
- The app DB stores application state, audit data, and learning metadata.

### Short-term memory

Short-term conversational memory is managed via LangGraph checkpointers in `src/agent/memory.py`.

Supported backends:

- SQLite for local development
- Postgres for shared production deployments
- in-memory fallback if optional packages are unavailable

This preserves thread continuity across turns.

### Long-term memory

Long-term personalization supports the requirement that different managers prefer different answer styles.

Supported modes:

- `vertex_memory_bank`
- `postgres`
- `user_prefs.json` bootstrap and mirror for portability

Examples of remembered preferences:

- prefers tables
- prefers bullets
- output formatting hints

## 5. Golden Bucket and Vertex architecture

The "Golden Bucket" requirement is implemented as a retrieval layer with storage and serving separation.

### Source of knowledge

The canonical analyst examples start in:

- `data/golden_trios.json`

### Generated retrieval artifacts

Sync jobs create:

- `trios_index.json`
- `trios_vertex.jsonl`
- `interactions_index.json`
- `interactions_vertex.jsonl`

These are cached locally under `data/.cache/` and can be uploaded to GCS.

### GCS role

Google Cloud Storage acts as the shared artifact store for:

- golden trio JSON
- embedding index cache
- Vertex import JSONL files
- interactions index outputs

It is the handoff point between offline indexing and production retrieval infrastructure.

### Vertex role

Vertex AI Vector Search is the production semantic retrieval tier.

It hosts:

- a deployed index for golden trios
- a deployed index for past successful interactions

Why this split is useful:

- GCS is cheap and durable for artifacts.
- Vertex is optimized for low-latency semantic nearest-neighbor search.
- Local cache gives a no-cloud fallback for development and resilience.

## 6. Learning loop and continuous improvement

The learning loop is orchestrated in `src/ops/jobs.py`.

The standard flow is:

1. Run offline eval as a regression gate.
2. Count new successful traces since the last sync.
3. Build a new interactions index if enough new traces exist.
4. Optionally rebuild and upload golden artifacts.
5. Optionally update Vertex indexes.
6. Record job outcomes in `ops_job_runs`.

This design prevents unreviewed behavior from being promoted blindly.

### Why this solves the learning requirement

At the user level:

- preferences are persisted and reused in future sessions

At the system level:

- successful traces become retrieval material
- regression evaluation runs before sync promotion
- ops history makes the promotion flow auditable

## 7. Safety, governance, and destructive operations

## PII masking

PII controls are implemented in `src/safety/pii.py`.

The policy is:

- PII may appear in SQL if needed for internal computation
- PII is masked before reaching the final answer
- raw email and phone values must never appear in the returned narrative

Protection exists at two levels:

- column-level masking for known sensitive fields
- text-level regex masking for residual email and phone values

This is stronger than relying on prompting alone.

## Prompt injection and scope control

Intent classification in `src/safety/intent.py` blocks:

- destructive SQL patterns
- "ignore previous instructions" style prompt injection
- system prompt extraction attempts
- non-analytics unsafe flows

The agent is also restricted by tool design, so even a bad prompt cannot call arbitrary execution tools.

## Destructive report deletion flow

The "delete saved reports" requirement is handled with a strict two-step confirmation flow in:

- `src/api/routes/reports.py`
- `src/storage/repository.py`

Flow:

1. User requests deletion by query text.
2. System creates a preview token and lists matching owned reports.
3. Token is stored with TTL in `delete_confirmations`.
4. User confirms using the token.
5. Reports are soft-deleted.
6. Audit events are written.

Important protections:

- users can only delete their own reports
- confirmation tokens expire
- tokens are single-use
- no delete occurs in the preview step
- all destructive actions are audited

This satisfies the high-stakes oversight requirement without a poor user experience.

## 8. Resilience and fallback behavior

The system is designed to degrade gracefully instead of failing hard.

### SQL resilience

The SQL tool:

- validates queries before execution
- enforces fully qualified table names
- classifies query failures
- returns retry hints
- caps SQL attempts with `MAX_SQL_ATTEMPTS`

This keeps costs bounded while still attempting recovery.

### Retrieval resilience

Golden retrieval degrades in order:

1. Vertex Vector Search
2. GCS-backed embedding cache
3. local token similarity fallback

Past interactions retrieval has a similar fallback path.

### Model-output resilience

If the model returns raw SQL text instead of properly using the tool, `src/agent/runner.py` attempts recovery by extracting the SQL, running it safely, masking the result, and returning a degraded but usable answer.

### Infrastructure resilience

The system supports multiple provider choices for chat:

- Gemini
- OpenRouter
- Ollama

This helps during quota issues or provider downtime.

## 9. Observability and debugging

Observability is implemented through:

- structured JSON logs in `src/observability/__init__.py`
- persisted trace runs and trace artifacts
- audit events for user actions
- optional LangSmith tracing
- health and ops endpoints

### Key runtime identifiers

Every turn is anchored by:

- `trace_id`
- `user_id`
- `thread_id`

This makes it possible to reconstruct exactly what happened in a failed or suspicious turn.

### Recommended metrics

The current design already captures most raw material needed for production monitoring. The most important metrics are:

- request count by endpoint
- successful vs failed turns
- SQL retry exhausted rate
- empty-result rate
- retrieval hit rate
- average latency per turn
- p95 latency
- quota error rate
- delete preview to delete confirm conversion rate
- learning-loop job success rate

## 10. Persona and non-developer prompt management

Weekly tone changes must be possible without redeployment.

This is solved by externalized prompt assets:

- `AGENTS.md`
- `skills/report-writing/SKILL.md`
- `config/persona.yaml`

Because these instructions are file-based and loaded at runtime, non-code stakeholders can update style and tone with much lower risk than editing orchestration logic.

## End-to-end data flow

## Analytical question flow

1. User sends a question through CLI or API.
2. `AgentRunner` creates request context and trace metadata.
3. Intent classifier screens for blocked or destructive patterns.
4. Planner decides route and whether to load golden examples or prior interactions.
5. Deep Agent receives the question plus any retrieved context.
6. Agent calls schema lookup, retrieval tools, and `execute_sql_query` as needed.
7. SQL is sanitized and run against BigQuery.
8. Result rows are masked for PII before report generation.
9. Final answer is returned in analyst style.
10. Messages, traces, events, and optional saved report are persisted.

## Learning-loop flow

1. Successful `trace_runs` accumulate in the app DB.
2. Offline eval is executed as a quality gate.
3. Successful traces are embedded into an interactions index.
4. Artifacts are cached locally and optionally uploaded to GCS.
5. Vertex indexes are updated or rebuilt from GCS JSONL.
6. Future user queries retrieve from those updated indexes.

## Requirement-by-requirement mapping

| Requirement | Solution in this design |
|-------------|--------------------------|
| Hybrid intelligence | Live BigQuery facts plus Golden Bucket retrieval and past interactions retrieval |
| Safety and PII masking | SQL sanitization, masked dataframes, text masking, intent guardrails, restricted toolset |
| High-stakes destructive ops | Two-step delete preview and confirmation with TTL, ownership enforcement, and audit trail |
| Continuous improvement | user preferences, persisted traces, interactions sync, eval gate, optional Vertex promotion |
| Resilience | retry hints, capped SQL attempts, retrieval fallbacks, provider alternatives, raw-SQL recovery |
| Quality assurance | offline eval set, golden examples, regression gate before learning promotion |
| Observability | structured logs, trace artifacts, audit events, health endpoint, ops status, optional LangSmith |
| Persona agility | prompt and persona files stored outside business logic and loaded dynamically |

## Technology choices

### BigQuery

BigQuery fits because the public `thelook_ecommerce` dataset lives there and the workload is analytics-heavy, not transactional.

### Deep Agents / LangChain-style tools

The system needs controlled tool use, not just a single prompt. The tool boundary is what makes the agent governable.

### GCS plus Vertex Vector Search

This is the cleanest cloud-native split for retrieval:

- GCS for artifact durability and interchange
- Vertex for semantic search latency and scalability

### SQLite or Postgres

SQLite keeps the prototype easy to run on another machine. Postgres provides the production path for shared persistence and migrations.

### Externalized prompts and skills

This makes the system easier to adjust operationally without redeploying the whole stack for every tone change.

## Prototype scope vs production path

What is already production-shaped:

- clear separation between analytics data and app state
- read-only SQL execution
- auditability
- retrieval-backed reasoning
- learning-loop scaffolding
- API surface for integration

What would be the next production upgrades:

- stronger auth and RBAC beyond `X-User-Id` and ops key
- standardized API error envelopes
- async job model for long-running analytics
- pagination and filtering for report endpoints
- hosted metrics dashboards and alerts
- CI evaluation gates tied to deployment

## Run and verify

For setup and example commands, see:

- `docs/SETUP.md`
- `README.md`

Recommended local validation:

1. Run `retail chat` and ask revenue, schema, and customer-behavior questions.
2. Run `retail api --reload` and test `/docs`.
3. Run `retail eval`.
4. Run `retail test -q`.
5. Run `retail learn status` and `retail learn run`.

This document is the architecture diagram and detailed technical explanation for the system.
