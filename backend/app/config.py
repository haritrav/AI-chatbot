"""Application configuration loaded from environment variables with strict validation."""

from functools import lru_cache
import os
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(RuntimeError):
    """Raised when a required external service credential or setting is missing."""


BASE_DIR = Path(__file__).resolve().parent.parent
IS_VERCEL = bool(os.getenv("VERCEL"))
DEFAULT_CHROMA_DIR = "/tmp/chroma_db" if IS_VERCEL else str(BASE_DIR / "chroma_db")
DEFAULT_UPLOAD_DIR = "/tmp/uploads" if IS_VERCEL else str(BASE_DIR / "storage" / "uploads")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR / ".env"), str(BASE_DIR.parent / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "SupportIQ"
    APP_ENV: str = "development"
    FRONTEND_URL: str = "http://localhost:3000"
    BACKEND_URL: str = "http://localhost:8000"
    CORS_ORIGINS: str = "http://localhost:3000"
    CORS_ORIGIN_REGEX: str = ""

    # Database (accepts DATABASE_URL or Vercel Storage/Supabase POSTGRES_URL fallbacks)
    DATABASE_URL: str = ""
    POSTGRES_URL: str = ""
    POSTGRES_URL_NON_POOLING: str = ""
    SUPABASE_DB_URL: str = ""

    # JWT & Session Security
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    REFRESH_TOKEN_REMEMBER_DAYS: int = 30
    EMAIL_VERIFICATION_EXPIRE_MINUTES: int = 30
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30
    COOKIE_SECURE: bool = False

    # LLM & Embeddings
    LLM_PROVIDER: str = "openai"
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = ""
    ANTHROPIC_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    GEMINI_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    GROQ_API_KEY: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"
    ANTHROPIC_MODEL: str = "claude-3-5-sonnet-latest"
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    LLM_TIMEOUT_SECONDS: int = 30
    LLM_MAX_TOKENS: int = 800

    # RAG & Storage
    CHROMA_PERSIST_DIRECTORY: str = DEFAULT_CHROMA_DIR
    CHROMA_COLLECTION_NAME: str = "supportiq_knowledge_base"
    RAG_TOP_K: int = 4
    RAG_MIN_RELEVANCE_SCORE: float = 0.35
    CHUNK_SIZE: int = 700
    CHUNK_OVERLAP: int = 120
    UPLOAD_STORAGE_DIRECTORY: str = DEFAULT_UPLOAD_DIR
    MAX_UPLOAD_SIZE_MB: int = 10

    # SMTP Email
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_USE_TLS: bool = True
    EMAIL_FROM: str = ""
    SUPPORT_NOTIFICATION_EMAIL: str = ""

    # Rate Limiting
    AUTH_RATE_LIMIT_PER_MINUTE: int = 20
    CHAT_RATE_LIMIT_PER_MINUTE: int = 30

    # Suspicious Activity Detection & Risk Scoring
    SECURITY_RISK_UNUSUAL_FREQUENCY: int = 10
    SECURITY_RISK_FAILED_LOGIN: int = 20
    SECURITY_RISK_PROMPT_INJECTION: int = 25
    SECURITY_RISK_RESTRICTION_BYPASS: int = 25
    SECURITY_RISK_UNAUTHORIZED_ACCESS: int = 30
    SECURITY_RISK_UNAUTHORIZED_ADMIN: int = 40
    SECURITY_DECAY_HALF_LIFE_HOURS: int = 24
    SECURITY_EVENT_RETENTION_DAYS: int = 90
    SECURITY_DEDUP_WINDOW_SECONDS: int = 120
    SECURITY_FAILED_LOGIN_LOCKOUT_THRESHOLD: int = 5
    SECURITY_TEMP_RESTRICTION_MINUTES: int = 15

    @field_validator("CORS_ORIGINS")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        origins = [o.strip() for o in value.split(",") if o.strip()]
        if "*" in origins:
            raise ValueError("Wildcard '*' cannot be used in CORS_ORIGINS with credentialed authentication.")
        return value

    @field_validator("LLM_PROVIDER")
    @classmethod
    def validate_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"openai", "anthropic", "gemini", "groq"}:
            raise ValueError("LLM_PROVIDER must be one of 'openai', 'anthropic', 'gemini', or 'groq'")
        return normalized

    @property
    def cors_origins_list(self) -> List[str]:
        return [
            origin.strip().rstrip("/")
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def resolved_database_url(self) -> str:
        for candidate in (
            self.DATABASE_URL,
            self.POSTGRES_URL,
            self.POSTGRES_URL_NON_POOLING,
            self.SUPABASE_DB_URL,
        ):
            if candidate and candidate.strip():
                return candidate.strip()
        return ""

    def require_database_url(self) -> str:
        url = self.resolved_database_url
        if not url:
            raise ConfigurationError(
                "DATABASE_URL is not configured. Set DATABASE_URL (or connect Postgres/Supabase in Vercel so POSTGRES_URL is set) and redeploy."
            )
        return url

    def require_jwt_secret(self) -> str:
        secret = self.JWT_SECRET_KEY.strip()
        if not secret or len(secret) < 32:
            raise ConfigurationError(
                "JWT_SECRET_KEY is missing or too short (minimum 32 characters required). Set it in .env."
            )
        return secret

    def has_active_llm_credentials(self) -> bool:
        key_map = {
            "openai": self.OPENAI_API_KEY,
            "anthropic": self.ANTHROPIC_API_KEY,
            "gemini": self.GEMINI_API_KEY,
            "groq": self.GROQ_API_KEY,
        }
        return bool(key_map.get(self.LLM_PROVIDER, "").strip())

    def require_llm_credentials(self) -> None:
        env_var_map = {
            "openai": ("OPENAI_API_KEY", self.OPENAI_API_KEY),
            "anthropic": ("ANTHROPIC_API_KEY", self.ANTHROPIC_API_KEY),
            "gemini": ("GEMINI_API_KEY", self.GEMINI_API_KEY),
            "groq": ("GROQ_API_KEY", self.GROQ_API_KEY),
        }
        env_name, val = env_var_map.get(self.LLM_PROVIDER, ("OPENAI_API_KEY", ""))
        if not val.strip():
            raise ConfigurationError(
                f"{env_name} is missing while LLM_PROVIDER={self.LLM_PROVIDER}. Configure {env_name} in environment variables."
            )

    def require_smtp_credentials(self) -> None:
        missing = []
        if not self.SMTP_HOST.strip():
            missing.append("SMTP_HOST")
        if not self.SMTP_USERNAME.strip():
            missing.append("SMTP_USERNAME")
        if not self.SMTP_PASSWORD.strip():
            missing.append("SMTP_PASSWORD")
        if not self.EMAIL_FROM.strip():
            missing.append("EMAIL_FROM")
        if missing:
            raise ConfigurationError(
                f"SMTP email configuration is incomplete. Missing environment variables: {', '.join(missing)}."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
