"""Gemini embeddings for Trio indexing."""

from __future__ import annotations

from langchain_google_genai import GoogleGenerativeAIEmbeddings

from src.settings import GEMINI_API_KEY, GEMINI_EMBEDDING_MODEL


def get_embedding_model() -> GoogleGenerativeAIEmbeddings:
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY required for embeddings")
    return GoogleGenerativeAIEmbeddings(
        model=GEMINI_EMBEDDING_MODEL,
        google_api_key=GEMINI_API_KEY,
    )


def embed_texts(texts: list[str]) -> list[list[float]]:
    model = get_embedding_model()
    return model.embed_documents(texts)


def embed_query(text: str) -> list[float]:
    model = get_embedding_model()
    return model.embed_query(text)
