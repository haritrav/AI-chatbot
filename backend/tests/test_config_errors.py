"""Configuration validation tests ensuring missing external credentials fail explicitly."""

import pytest

from app.config import ConfigurationError, get_settings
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

    monkeypatch.setenv("SMTP_HOST", "")
    monkeypatch.setenv("SMTP_USERNAME", "")
    monkeypatch.setenv("SMTP_PASSWORD", "")
    monkeypatch.setenv("EMAIL_FROM", "")
    get_settings.cache_clear()
    with pytest.raises(ConfigurationError, match="SMTP_HOST"):
        email_service.send_email("user@example.com", "Subject", "Body", "<p>Body</p>")
