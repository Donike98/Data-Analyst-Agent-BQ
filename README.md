# Data Analyst Agent

Internal data agent for retail executives: natural-language questions → BigQuery SQL → executive reports.

This project is designed as a retail-focused data analyst assistant, not just a generic chatbot. It helps non-technical stakeholders ask business questions in plain language, translates them into safe analytical queries, retrieves relevant analyst patterns from the Golden Bucket, and returns concise, manager-friendly insights.

Typical use cases include:

- revenue and order trend analysis
- product and category performance
- customer behavior and spend analysis
- schema exploration for the analytics dataset
- saving, reviewing, and deleting generated reports safely

**Setup:** [docs/SETUP.md](docs/SETUP.md) · **Architecture:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · **Structure:** [docs/STRUCTURE.md](docs/STRUCTURE.md)

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e .          # installs `retail` CLI
cp .env.example .env      # GEMINI_API_KEY, BQ_PROJECT_ID, Vertex
gcloud auth application-default login

retail chat
```

## Common commands

```bash
retail api --reload          # http://127.0.0.1:8000/docs
retail eval                  # offline QA
retail test -q               # unit tests
retail sync golden           # embeddings + GCS
retail learn run             # production learning loop
retail docker up -d --build  # after §5–7 in docs/SETUP.md
```

Same without install: `python -m src.manage chat`

## Stack

- **Deep Agents** + LLM planner → BigQuery (`bigquery-public-data.thelook_ecommerce`)
- **RAG (GCP):** Vertex Vector Search for golden analyst trios + past interactions; **GCS** bucket for index backup / sync (`retail sync golden`)
- **Memory:** short-term thread state in **Postgres** (or SQLite locally); long-term user prefs in **Vertex AI Memory Bank** on GCP (`MEMORY_LONG_TERM_MODE=vertex_memory_bank`)
- **Postgres:** traces, reports, session messages
- PII masking · SQL retry cap · optional LangSmith

## License

Internal retail analytics agent — proprietary.
