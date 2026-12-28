"""FastAPI application entrypoint for SupportIQ."""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import ConfigurationError, get_settings
from app.routes import admin, auth, chat, contact, documents, tickets, users


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    # Validate critical database & JWT config at startup in non-test environments
    if settings.APP_ENV != "test":
        settings.require_database_url()
        settings.require_jwt_secret()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="SupportIQ API",
        description="AI-Powered Customer Support Platform with RAG, Layered Guardrails, and Human Escalation",
        version="1.0.0",
        lifespan=lifespan,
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

    @app.get("/api/health", tags=["Health"])
    def health_check():
        return {"status": "ok", "service": "SupportIQ API"}

    app.include_router(auth.router)
    app.include_router(chat.router)
    app.include_router(documents.router)
    app.include_router(tickets.router)
    app.include_router(admin.router)
    app.include_router(users.router)
    app.include_router(contact.router)

    return app


app = create_app()
