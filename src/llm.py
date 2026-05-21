"""LLM providers: Gemini, OpenRouter, Ollama via LangChain init_chat_model."""

from __future__ import annotations

import re
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from langchain.chat_models import init_chat_model
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI

from src.settings import (
    GEMINI_API_KEY,
    GEMINI_FALLBACK_MODEL,
    GEMINI_MODEL,
    LLM_CONFIG_PATH,
    LLM_PROVIDER,
    OLLAMA_BASE_URL,
    OPENROUTER_API_KEY,
    OPENROUTER_MODEL,
    OLLAMA_MODEL,
)

ROOT = Path(__file__).resolve().parent.parent


class LLMError(Exception):
    pass


class QuotaExceededError(LLMError):
    """Gemini free-tier or rate limit hit."""


def _load_llm_yaml() -> dict[str, Any]:
    if not LLM_CONFIG_PATH.exists():
        return {}
    return yaml.safe_load(LLM_CONFIG_PATH.read_text(encoding="utf-8")) or {}


def _parse_retry_seconds(error: str) -> float | None:
    for pattern in (
        r"retry in ([\d.]+)s",
        r"'retryDelay': '(\d+)s'",
        r"retryDelay['\"]:\s*['\"]?(\d+)",
    ):
        m = re.search(pattern, error, re.IGNORECASE)
        if m:
            return float(m.group(1)) + 2.0
    return None


def is_quota_error(error: str) -> bool:
    lower = error.lower()
    return (
        "429" in lower
        or "resource_exhausted" in lower
        or "quota" in lower
        or "free tier is not available" in lower
    )


def is_billing_required_error(error: str) -> bool:
    return "free tier is not available" in error.lower()


def is_provider_blocked_error(error: str) -> bool:
    lower = error.lower()
    return (
        "just a moment" in lower
        or "cloudflare" in lower
        or "__cf_chl" in lower
        or "cdn-cgi/challenge" in lower
        or "<!doctype html>" in lower[:200]
    )


def format_api_error(exc: Exception, *, model: str | None = None) -> str:
    raw = str(exc)
    name = model or GEMINI_MODEL
    if is_quota_error(raw):
        return _friendly_quota_message(name, raw)
    if is_provider_blocked_error(raw):
        return (
            "OpenRouter blocked this request (Cloudflare challenge — common on free models from scripts).\n"
            "Fix options:\n"
            "  1. In .env set LLM_PROVIDER=gemini (if you have quota)\n"
            "  2. Set LLM_PROVIDER=ollama and run a local model\n"
            "  3. Retry later or switch LLM_PROVIDER\n"
            "  4. Try a paid OpenRouter model or call OpenRouter from a browser session"
        )
    if len(raw) > 800 and "<html" in raw.lower():
        return (
            "The LLM API returned an HTML error page instead of a response. "
            "Check LLM_PROVIDER and API keys in .env (see docs/SETUP.md)."
        )
    return raw[:2000] if len(raw) > 2000 else raw


def _free_tier_exhausted(raw: str) -> bool:
    """Free tier limit 0 — waiting seconds will not help until billing or daily reset."""
    lower = raw.lower()
    return "limit: 0" in lower or "limit:0" in lower


def _friendly_quota_message(model: str, raw: str) -> str:
    if is_billing_required_error(raw) or _free_tier_exhausted(raw):
        return (
            f"Gemini free tier is exhausted for `{model}` (limit: 0 on AI Studio key).\n"
            "This is not an agent or Vertex Vector Search bug.\n"
            "Fix (keep Gemini):\n"
            "  1. Enable billing: https://aistudio.google.com/ (same API key)\n"
            "  2. Or wait for daily reset: https://ai.dev/rate-limit\n"
            "  3. Or create a new API key with quota remaining\n"
            "Or set LLM_PROVIDER=ollama for local chat."
        )
    wait = _parse_retry_seconds(raw)
    wait_hint = f" Wait about {int(wait)} seconds and try again." if wait else ""
    return (
        f"Gemini API quota exceeded for model `{model}` (free tier).{wait_hint}\n"
        "Fix options:\n"
        "  1. Enable billing at https://aistudio.google.com/\n"
        "  2. Set LLM_PROVIDER=ollama for local inference\n"
        "  3. Wait for daily reset: https://ai.dev/rate-limit"
    )


def _gemini_llm(model: str) -> ChatGoogleGenerativeAI:
    if not GEMINI_API_KEY:
        raise LLMError(
            "GEMINI_API_KEY is not set. Or switch to LLM_PROVIDER=openrouter — see docs/SETUP.md"
        )
    return ChatGoogleGenerativeAI(
        model=model,
        google_api_key=GEMINI_API_KEY,
        temperature=0.1,
    )


def _openrouter_llm(model: str, cfg: dict[str, Any]) -> BaseChatModel:
    if not OPENROUTER_API_KEY:
        raise LLMError(
            "OPENROUTER_API_KEY is not set. Get a key at https://openrouter.ai/settings/keys"
        )
    params = cfg.get("parameters", {})
    or_cfg = cfg.get("openrouter", {})
    default_headers = {
        "HTTP-Referer": "https://github.com/retail-data-agent",
        "X-Title": "retail-analytics-agent",
    }
    return init_chat_model(
        model=model,
        model_provider="openai",
        api_key=OPENROUTER_API_KEY,
        base_url="https://openrouter.ai/api/v1",
        default_headers=default_headers,
        temperature=params.get("temperature", 0.1),
        max_tokens=params.get("max_tokens", 4096),
        top_p=params.get("top_p", 0.9),
        timeout=or_cfg.get("timeout", 60),
        max_retries=or_cfg.get("max_retries", 3),
    )


def _ollama_llm(model: str, cfg: dict[str, Any]) -> BaseChatModel:
    params = cfg.get("parameters", {})
    ol_cfg = cfg.get("ollama", {})
    base_url = OLLAMA_BASE_URL or ol_cfg.get("base_url", "http://localhost:11434")
    return init_chat_model(
        model=model,
        model_provider="ollama",
        base_url=base_url,
        temperature=params.get("temperature", 0.1),
        num_predict=params.get("max_tokens", 4096),
        top_p=params.get("top_p", 0.9),
        timeout=ol_cfg.get("timeout", 120),
    )


@lru_cache(maxsize=8)
def get_llm(model: str | None = None) -> BaseChatModel:
    """Return chat model for Deep Agents (gemini | openrouter | ollama)."""
    yaml_cfg = _load_llm_yaml().get("llm", {})
    platform = (LLM_PROVIDER or yaml_cfg.get("platform", "gemini")).lower()

    if platform == "gemini":
        return _gemini_llm(model or GEMINI_MODEL)

    model_name = model or yaml_cfg.get("model", {}).get("name", "")
    if platform == "openrouter":
        name = OPENROUTER_MODEL or model_name or "amazon/nova-2-lite-v1:free"
        return _openrouter_llm(name, yaml_cfg)
    if platform == "ollama":
        name = OLLAMA_MODEL or model_name or "llama3.2"
        return _ollama_llm(name, yaml_cfg)

    raise LLMError(f"Unknown LLM_PROVIDER={platform}. Use gemini, openrouter, or ollama.")


def invoke_with_retry(
    messages: list,
    *,
    max_retries: int = 3,
    base_delay: float = 2.0,
) -> str:
    if LLM_PROVIDER.lower() in ("openrouter", "ollama"):
        llm = get_llm()
        response = llm.invoke(messages)
        return response.content if hasattr(response, "content") else str(response)

    models_to_try = [GEMINI_MODEL]
    if GEMINI_FALLBACK_MODEL and GEMINI_FALLBACK_MODEL not in models_to_try:
        models_to_try.append(GEMINI_FALLBACK_MODEL)

    last_err: Exception | None = None
    for model in models_to_try:
        llm = get_llm(model)
        for attempt in range(max_retries):
            try:
                response = llm.invoke(messages)
                return response.content if hasattr(response, "content") else str(response)
            except Exception as e:
                last_err = e
                err_text = str(e)
                if is_quota_error(err_text):
                    wait = _parse_retry_seconds(err_text) or base_delay * (2**attempt)
                    if attempt < max_retries - 1:
                        time.sleep(min(wait, 120.0))
                        continue
                    break
                raise LLMError(err_text) from e

    raw = str(last_err) if last_err else "unknown error"
    if is_quota_error(raw):
        raise QuotaExceededError(_friendly_quota_message(GEMINI_MODEL, raw)) from last_err
    raise LLMError(f"LLM unavailable after retries: {last_err}") from last_err


def extract_sql(text: str) -> str:
    from src.safety.pii import normalize_sql

    text = text.strip()
    if "```sql" in text.lower():
        start = text.lower().index("```sql") + 6
        end = text.find("```", start)
        if end > start:
            return normalize_sql(text[start:end])
    if "```" in text:
        start = text.index("```") + 3
        end = text.find("```", start)
        if end > start:
            return normalize_sql(text[start:end])
    return normalize_sql(text)
