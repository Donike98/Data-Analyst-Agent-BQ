import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
DATASET = "bigquery-public-data.thelook_ecommerce"
TABLES = ("orders", "order_items", "products", "users")
MAX_SQL_ATTEMPTS = int(os.getenv("MAX_SQL_ATTEMPTS", "3"))
MAX_RESULT_ROWS = 100

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash-lite")
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-1.5-flash")

# LLM provider: gemini | openrouter | ollama
# OpenRouter / Ollama via LangChain when LLM_PROVIDER is not gemini
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini")

LLM_CONFIG_PATH = ROOT / "config" / "llm.yaml"
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
MANAGER_ID = os.getenv("MANAGER_ID", "manager_a")
BQ_PROJECT_ID = os.getenv("BQ_PROJECT_ID") or None

PERSONA_PATH = ROOT / "config" / "persona.yaml"
SCHEMA_HINTS_PATH = ROOT / "config" / "schema_hints.yaml"
GOLDEN_TRIOS_PATH = ROOT / "data" / "golden_trios.json"
GOLDEN_INDEX_CACHE = ROOT / "data" / ".cache" / "trios_index.json"
GOLDEN_INDEX_VERTEX_JSONL = ROOT / "data" / ".cache" / "trios_vertex.jsonl"
GOLDEN_INTERACTIONS_CACHE = ROOT / "data" / ".cache" / "interactions_index.json"
GOLDEN_INTERACTIONS_VERTEX_JSONL = ROOT / "data" / ".cache" / "interactions_vertex.jsonl"
USER_PREFS_PATH = ROOT / "data" / "user_prefs.json"

# Golden Bucket data lake (GCS + optional Vertex Vector Search)
# https://cloud.google.com/storage | https://cloud.google.com/vertex-ai/docs/vector-search/overview
EMBEDDING_DIMENSION = int(os.getenv("EMBEDDING_DIMENSION", "3072"))
# local | gcs | vertex (semantic search; no Postgres pgvector store)
GOLDEN_BUCKET_MODE = os.getenv("GOLDEN_BUCKET_MODE", "gcs")
GCS_GOLDEN_BUCKET = os.getenv("GCS_GOLDEN_BUCKET", "")
GCS_GOLDEN_PREFIX = os.getenv("GCS_GOLDEN_PREFIX", "golden-bucket/")
GOLDEN_TRIOS_BLOB = os.getenv("GOLDEN_TRIOS_BLOB", "trios/golden_trios.json")
GOLDEN_INDEX_BLOB = os.getenv("GOLDEN_INDEX_BLOB", "trios/trios_index.json")
GEMINI_EMBEDDING_MODEL = os.getenv("GEMINI_EMBEDDING_MODEL", "models/gemini-embedding-001")
VERTEX_AI_LOCATION = os.getenv("VERTEX_AI_LOCATION", "us-central1")
VERTEX_INDEX_ENDPOINT = os.getenv("VERTEX_INDEX_ENDPOINT", "")
VERTEX_DEPLOYED_INDEX_ID = os.getenv("VERTEX_DEPLOYED_INDEX_ID", "")
GOLDEN_VERTEX_JSONL_BLOB = os.getenv("GOLDEN_VERTEX_JSONL_BLOB", "trios/trios_vertex.jsonl")
GOLDEN_INTERACTIONS_BLOB = os.getenv("GOLDEN_INTERACTIONS_BLOB", "interactions/interactions_vertex.jsonl")
GOLDEN_INTERACTIONS_INDEX_BLOB = os.getenv(
    "GOLDEN_INTERACTIONS_INDEX_BLOB", "interactions/interactions_index.json"
)

# Past interactions: local | gcs (cache) | vertex
INTERACTIONS_SEARCH_MODE = os.getenv("INTERACTIONS_SEARCH_MODE", "local")
VERTEX_INTERACTIONS_INDEX_ENDPOINT = os.getenv(
    "VERTEX_INTERACTIONS_INDEX_ENDPOINT", VERTEX_INDEX_ENDPOINT
)
VERTEX_INTERACTIONS_DEPLOYED_INDEX_ID = os.getenv("VERTEX_INTERACTIONS_DEPLOYED_INDEX_ID", "")

# Vertex Vector Search batch ops (ops_learn --vertex-deploy)
VERTEX_GCP_PROJECT = os.getenv("VERTEX_GCP_PROJECT", "") or os.getenv("BQ_PROJECT_ID", "")
VERTEX_GCS_BUCKET = os.getenv("VERTEX_GCS_BUCKET", "") or GCS_GOLDEN_BUCKET
VERTEX_TRIOS_INDEX_ID = os.getenv("VERTEX_TRIOS_INDEX_ID", "")
VERTEX_INTERACTIONS_INDEX_ID = os.getenv("VERTEX_INTERACTIONS_INDEX_ID", "")
VERTEX_DEPLOY_SKIP_ENDPOINT = os.getenv("VERTEX_DEPLOY_SKIP_ENDPOINT", "true").lower() == "true"
LEARNING_VERTEX_DEPLOY = os.getenv("LEARNING_VERTEX_DEPLOY", "false").lower() == "true"

# Memory backends: memory | sqlite | postgres
# https://docs.langchain.com/oss/python/langgraph/add-memory
MEMORY_CHECKPOINTER = os.getenv("MEMORY_CHECKPOINTER", "sqlite")
MEMORY_DB_URI = os.getenv("MEMORY_DB_URI", "")
# Long-term memory: vertex_memory_bank (Google) | postgres (LangGraph PostgresStore)
MEMORY_LONG_TERM_MODE = os.getenv("MEMORY_LONG_TERM_MODE", "vertex_memory_bank")
VERTEX_AGENT_ENGINE_NAME = os.getenv("VERTEX_AGENT_ENGINE_NAME", "").strip()
MEMORY_BANK_TOP_K = int(os.getenv("MEMORY_BANK_TOP_K", "10"))

# App API / persistence
APP_DB_URI = os.getenv("APP_DB_URI", f"sqlite:///{ROOT / 'data' / 'app.db'}")
DELETE_CONFIRM_TTL_MINUTES = int(os.getenv("DELETE_CONFIRM_TTL_MINUTES", "15"))
# Redis removed — was health-check only, not used for memory or cache
RUN_MIGRATIONS_ON_STARTUP = os.getenv("RUN_MIGRATIONS_ON_STARTUP", "false").lower() == "true"

# Continuous improvement (learning loop worker + ops API)
LEARNING_WORKER_ENABLED = os.getenv("LEARNING_WORKER_ENABLED", "false").lower() == "true"
LEARNING_SYNC_INTERVAL_HOURS = float(os.getenv("LEARNING_SYNC_INTERVAL_HOURS", "24"))
LEARNING_MIN_NEW_TRACES = int(os.getenv("LEARNING_MIN_NEW_TRACES", "3"))
LEARNING_RUN_EVAL_ON_SYNC = os.getenv("LEARNING_RUN_EVAL_ON_SYNC", "true").lower() == "true"
LEARNING_UPLOAD_GCS = os.getenv("LEARNING_UPLOAD_GCS", "true").lower() == "true"
OPS_API_KEY = os.getenv("OPS_API_KEY", "")

# LangSmith — traces, evals, hallucination review (https://smith.langchain.com)
LANGSMITH_TRACING = os.getenv("LANGSMITH_TRACING", "false").lower() == "true"
LANGSMITH_API_KEY = os.getenv("LANGSMITH_API_KEY", "") or os.getenv("LANGCHAIN_API_KEY", "")
LANGSMITH_PROJECT = os.getenv("LANGSMITH_PROJECT", "retail-data-agent")
LANGSMITH_ENDPOINT = os.getenv("LANGSMITH_ENDPOINT", "")
