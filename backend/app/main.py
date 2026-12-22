"""JARVIS local API application entry point."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError

from app.agent_runtime import AgentRuntime
from app.api import router as persistence_router
from app.chat import ProviderFailure
from app.chat_api import router as chat_router
from app.config import Settings
from app.costs import ensure_cost_catalog
from app.creative import CreativeError, CreativeStudioService, OpenAIImageProvider
from app.creative_api import router as creative_router
from app.database import Database
from app.logging_config import configure_logging
from app.memory import KnowledgeInputError
from app.memory_api import router as memory_router
from app.project_api import router as project_router
from app.project_execution import ExecutionService
from app.project_execution_api import router as project_execution_router
from app.research_api import router as research_router
from app.schemas import HealthResponse
from app.services import (
    ConversationNotFoundError,
    CredentialLikeValueError,
    SettingsUnavailableError,
    UnsafeMessageError,
    UnsupportedSettingError,
)
from app.task_api import router as task_router
from app.usage_api import router as usage_router

logger = logging.getLogger("jarvis.persistence")


def create_app(settings: Settings | None = None, database: Database | None = None) -> FastAPI:
    """Build the API with validated settings and an injectable local database."""
    app_settings = settings or Settings()
    configure_logging(app_settings.log_level)
    try:
        app_database = database or Database.for_data_dir(app_settings.data_dir)
    except (OSError, ValueError) as exc:
        logger.error("database configuration failed (%s)", type(exc).__name__)
        raise RuntimeError("The local database could not be configured.") from None

    agent_runtime = AgentRuntime(app_database, app_settings)
    image_provider = (
        OpenAIImageProvider(app_settings.openai_api_key.get_secret_value())
        if app_settings.image_generation_enabled and app_settings.openai_api_key
        else None
    )
    creative_studio_service = CreativeStudioService(app_database, app_settings, image_provider)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        database_initialized = False
        try:
            try:
                app_database.migrate()
                ensure_cost_catalog(app_database, app_settings)
                database_initialized = True
            except Exception as exc:
                logger.error("database initialization failed (%s)", type(exc).__name__)
                raise RuntimeError("The local database could not be initialized.") from None
            await agent_runtime.recover()
            await creative_studio_service.recover()
            yield
        finally:
            try:
                if database_initialized:
                    await agent_runtime.shutdown()
            finally:
                try:
                    await creative_studio_service.shutdown()
                finally:
                    app_database.dispose()

    application = FastAPI(
        title="JARVIS Local API",
        version="0.2.0",
        lifespan=lifespan,
    )
    application.state.database = app_database
    application.state.settings = app_settings
    application.state.agent_runtime = agent_runtime
    application.state.project_execution_service = ExecutionService(app_settings)
    application.state.creative_studio_service = creative_studio_service
    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    api = APIRouter(prefix="/api/v1")

    @api.get("/health", response_model=HealthResponse, tags=["health"])
    def health() -> HealthResponse:
        """Report that the local API process can serve requests."""
        return HealthResponse(status="ok")

    application.include_router(api)
    application.include_router(persistence_router)
    application.include_router(chat_router)
    application.include_router(task_router)
    application.include_router(usage_router)
    application.include_router(project_router)
    application.include_router(project_execution_router)
    application.include_router(memory_router)
    application.include_router(research_router)
    application.include_router(creative_router)

    @application.exception_handler(CreativeError)
    async def creative_error(_: Request, exc: CreativeError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code, content={"code": exc.code, "message": exc.message}
        )

    @application.exception_handler(KnowledgeInputError)
    async def knowledge_input_error(_: Request, exc: KnowledgeInputError) -> JSONResponse:
        return JSONResponse(
            status_code=422, content={"code": "knowledge_input_invalid", "message": str(exc)}
        )

    @application.exception_handler(ProviderFailure)
    async def provider_failure(_: Request, exc: ProviderFailure) -> JSONResponse:
        code = 422 if exc.code == "model_not_available" else 503
        return JSONResponse(
            status_code=code,
            content={"code": exc.code, "message": exc.message},
        )

    @application.exception_handler(ConversationNotFoundError)
    async def conversation_not_found(_: Request, __: ConversationNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={
                "code": "conversation_not_found",
                "message": "The conversation was not found.",
            },
        )

    @application.exception_handler(CredentialLikeValueError)
    async def credential_like_value(_: Request, __: CredentialLikeValueError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "code": "credential_like_value",
                "message": "Values that resemble credentials cannot be stored here.",
            },
        )

    @application.exception_handler(UnsafeMessageError)
    async def unsafe_message(_: Request, __: UnsafeMessageError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"code": "unsafe_message", "message": "Message content is not accepted."},
        )

    @application.exception_handler(UnsupportedSettingError)
    async def unsupported_setting(_: Request, __: UnsupportedSettingError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "code": "unsupported_setting",
                "message": "The setting update is not supported.",
            },
        )

    @application.exception_handler(SettingsUnavailableError)
    async def settings_unavailable(_: Request, __: SettingsUnavailableError) -> JSONResponse:
        logger.error("application settings row unavailable")
        return JSONResponse(
            status_code=503,
            content={
                "code": "settings_unavailable",
                "message": "Application settings are unavailable.",
            },
        )

    @application.exception_handler(RequestValidationError)
    async def request_validation_error(_: Request, __: RequestValidationError) -> JSONResponse:
        # FastAPI's default error body includes submitted values. Keep credentials out of errors.
        return JSONResponse(
            status_code=422,
            content={"code": "validation_error", "message": "The request could not be accepted."},
        )

    @application.exception_handler(IntegrityError)
    async def integrity_error(_: Request, exc: IntegrityError) -> JSONResponse:
        logger.error("database constraint failure (%s)", type(exc).__name__)
        return JSONResponse(
            status_code=409,
            content={
                "code": "database_conflict",
                "message": "The requested change conflicts with stored data.",
            },
        )

    @application.exception_handler(OperationalError)
    async def operational_error(_: Request, exc: OperationalError) -> JSONResponse:
        logger.error("database unavailable (%s)", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={
                "code": "database_unavailable",
                "message": "The local database is temporarily unavailable.",
            },
        )

    @application.exception_handler(SQLAlchemyError)
    async def database_error(_: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.error("database operation failed (%s)", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={
                "code": "database_error",
                "message": "The database operation could not be completed.",
            },
        )

    return application


app = create_app()
