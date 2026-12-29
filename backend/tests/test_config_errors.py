"""Configuration validation tests ensuring missing external credentials fail explicitly."""

import pytest

from app.config import ConfigurationError, get_settings
from app.database.session import _normalize_db_url
from app.rag.llm_client import get_llm_client, set_llm_client
from app.services.email_service import email_service


def test_missing_credentials_raise_clear_configuration_errors(monkeypatch: pytest.MonkeyPatch):
    set_llm_client(None)

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    with pytest.raises(ConfigurationError, match="OPENAI_API_KEY"):
        get_llm_client()

    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    get_settings.cache_clear()
    with pytest.raises(ConfigurationError, match="ANTHROPIC_API_KEY"):
        get_llm_client()

    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    with pytest.raises(ConfigurationError, match="GEMINI_API_KEY"):
        get_llm_client()

    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()
    with pytest.raises(ConfigurationError, match="GROQ_API_KEY"):
        get_llm_client()

    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    get_settings.cache_clear()
    gemini_client = get_llm_client()
    assert gemini_client.model == "gemini-2.5-flash"
    assert "generativelanguage.googleapis.com" in str(gemini_client.client.base_url)
    assert gemini_client._is_gemini_endpoint() is True

    # Test dynamic Gemini model discovery fallback when primary model returns 404
    import httpx
    import app.rag.llm_client as llm_mod

    llm_mod._resolved_gemini_model = None

    def fake_get(url, headers=None, timeout=15.0):
        req = httpx.Request("GET", url)
        return httpx.Response(
            200,
            request=req,
            json={
                "models": [
                    {"name": "models/gemini-embedding-001", "supportedGenerationMethods": ["embedContent"]},
                    {"name": "models/gemini-2.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                ]
            },
        )

    def fake_post(url, headers=None, json=None, timeout=30.0):
        req = httpx.Request("POST", url)
        if "gemini-2.5-flash-lite" in url:
            return httpx.Response(
                200,
                request=req,
                json={"candidates": [{"content": {"parts": [{"text": "Returns are allowed within 30 days."}]}}]},
            )
        return httpx.Response(404, request=req, json={"error": {"message": "Not found"}})

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(httpx, "post", fake_post)
    try:
        answer = gemini_client._native_gemini_generate("sys", "What is return policy?")
        assert "30 days" in answer
        assert llm_mod._resolved_gemini_model == "gemini-2.5-flash-lite"
    finally:
        llm_mod._resolved_gemini_model = None

    from app.rag.embeddings import get_embedding_provider, set_embedding_provider
    set_embedding_provider(None)
    monkeypatch.setenv("EMBEDDING_MODEL", "gemini-embedding-001")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    get_settings.cache_clear()
    emb_provider = get_embedding_provider()
    assert emb_provider.model == "gemini-embedding-001"
    assert "generativelanguage.googleapis.com" in str(emb_provider.client.base_url)

    monkeypatch.setenv("SMTP_HOST", "")
    monkeypatch.setenv("SMTP_USERNAME", "")
    monkeypatch.setenv("SMTP_PASSWORD", "")
    monkeypatch.setenv("EMAIL_FROM", "")
    get_settings.cache_clear()
    with pytest.raises(ConfigurationError, match="SMTP_HOST"):
        email_service.send_email("user@example.com", "Subject", "Body", "<p>Body</p>")


def test_postgres_url_fallback_and_normalization(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv(
        "POSTGRES_URL",
        "postgres://user:pass@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?supa=base-pooler.x&pgbouncer=true",
    )
    get_settings.cache_clear()
    raw = get_settings().require_database_url()
    normalized = _normalize_db_url(raw)
    assert normalized.startswith("postgresql+psycopg://")
    assert "supa=" not in normalized
    assert "pgbouncer=" not in normalized
    assert "sslmode=require" in normalized
