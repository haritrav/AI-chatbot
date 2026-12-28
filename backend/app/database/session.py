"""SQLAlchemy engine and session management."""

from collections.abc import Generator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all relational ORM models."""


_engine = None
_SessionLocal = None


def _normalize_db_url(raw_url: str) -> str:
    # Ensure psycopg3 driver is used for postgresql:// URLs
    if raw_url.startswith("postgres://"):
        raw_url = "postgresql://" + raw_url[len("postgres://") :]
    if raw_url.startswith("postgresql://") and "+psycopg" not in raw_url:
        raw_url = raw_url.replace("postgresql://", "postgresql+psycopg://", 1)

    if raw_url.startswith("postgresql+psycopg://"):
        parts = urlsplit(raw_url)
        # Strip non-libpq query params injected by Vercel/Supabase/Prisma (e.g. supa, pgbouncer)
        filtered_qs = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k.lower() not in {"supa", "pgbouncer"}
        ]
        # Cloud Postgres hosts (Supabase / Render / Neon) require TLS
        if (
            "supabase.co" in raw_url
            or "supabase.com" in raw_url
            or "render.com" in raw_url
            or "neon.tech" in raw_url
        ) and not any(k.lower() == "sslmode" for k, _ in filtered_qs):
            filtered_qs.append(("sslmode", "require"))
        raw_url = urlunsplit(parts._replace(query=urlencode(filtered_qs)))
    return raw_url


def get_engine():
    global _engine, _SessionLocal
    if _engine is None:
        settings = get_settings()
        db_url = _normalize_db_url(settings.require_database_url())
        connect_args = {}
        if db_url.startswith("sqlite"):
            connect_args = {"check_same_thread": False}
        elif ":6543" in db_url:
            # Supabase / PgBouncer transaction pooling requires disabling server-side prepared statements in psycopg3
            connect_args = {"prepare_threshold": None}
        engine_kwargs: dict = {
            "pool_pre_ping": True,
            "connect_args": connect_args,
        }
        if not db_url.startswith("sqlite"):
            engine_kwargs["pool_size"] = 5
            engine_kwargs["max_overflow"] = 10
        _engine = create_engine(db_url, **engine_kwargs)
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)
    return _engine


def reset_engine() -> None:
    """Reset cached engine (used by tests when overriding DATABASE_URL)."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


def get_session_factory() -> sessionmaker[Session]:
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
