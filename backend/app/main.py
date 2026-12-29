"""FastAPI application entrypoint for SupportIQ."""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.config import ConfigurationError, get_settings
from app.routes import admin, auth, chat, contact, documents, tickets, users


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="SupportIQ API",
        description="AI-Powered Customer Support Platform with RAG, Layered Guardrails, and Human Escalation",
        version="1.0.0",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def catch_unhandled_errors_with_cors(request: Request, call_next):
        """Convert unexpected exceptions inside CORSMiddleware so browsers still receive CORS headers."""
        try:
            return await call_next(request)
        except Exception as exc:
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"detail": f"Internal server error: {type(exc).__name__}"},
            )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_origin_regex=settings.CORS_ORIGIN_REGEX.strip() or None,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    )

    @app.exception_handler(ConfigurationError)
    async def configuration_error_handler(_: Request, exc: ConfigurationError):
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": str(exc), "error_code": "CONFIGURATION_REQUIRED"},
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error_handler(_: Request, exc: SQLAlchemyError):
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": f"Database operation failed: {type(exc).__name__}",
                "error_code": "DATABASE_ERROR",
            },
        )

    @app.get("/api/health", tags=["Health"])
    def health_check():
        cfg = get_settings()
        llm_ok = (
            bool(cfg.OPENAI_API_KEY.strip())
            if cfg.LLM_PROVIDER == "openai"
            else bool(cfg.ANTHROPIC_API_KEY.strip())
        )
        smtp_ok = all(
            bool(v.strip())
            for v in (cfg.SMTP_HOST, cfg.SMTP_USERNAME, cfg.SMTP_PASSWORD, cfg.EMAIL_FROM)
        )
        return {
            "status": "ok",
            "service": "SupportIQ API",
            "configured": {
                "database": bool(cfg.resolved_database_url),
                "jwt": len(cfg.JWT_SECRET_KEY.strip()) >= 32,
                "smtp": smtp_ok,
                "llm": llm_ok,
            },
        }

    app.include_router(auth.router)
    app.include_router(chat.router)
    app.include_router(documents.router)
    app.include_router(tickets.router)
    app.include_router(admin.router)
    app.include_router(users.router)
    app.include_router(contact.router)

    return app


app = create_app()
