"""FastAPI application entrypoint for OnionGrade AI."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from src.api.dependencies import PipelineUnavailableError
from src.api.health import router as health_router
from src.api.inspections import router as inspections_router
from src.api.rules import router as rules_router
from src.config import get_settings
from src.database.connection import init_db
from src.database.db_service import DatabaseServiceError, RecordNotFoundError
from src.storage.image_store import ImageStore, StorageError


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        init_db()
        ImageStore(
            storage_root=get_settings().storage_dir,
            media_url_prefix=get_settings().media_url_prefix,
            max_file_size_bytes=get_settings().max_upload_size_bytes,
        ).ensure_directories()
        yield

    application = FastAPI(
        title="OnionGrade AI REST API",
        version="0.1.0",
        description=(
            "Asynchronous FastAPI backend for onion quality assessment, "
            "human-in-the-loop review, relational audit logging, and media storage."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # Enable CORS for the local React (Vite) development server.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Global exception handlers for domain errors.
    @application.exception_handler(RecordNotFoundError)
    async def _handle_not_found(_request: Request, exc: RecordNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"error": "not_found", "detail": str(exc)},
        )

    @application.exception_handler(PipelineUnavailableError)
    async def _handle_pipeline_unavailable(
        _request: Request, exc: PipelineUnavailableError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "error": "pipeline_unavailable",
                "detail": exc.message,
                "missing_modules": exc.missing_modules,
            },
        )

    @application.exception_handler(StorageError)
    async def _handle_storage_error(_request: Request, exc: StorageError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "storage_validation_error", "detail": str(exc)},
        )

    @application.exception_handler(DatabaseServiceError)
    async def _handle_db_error(_request: Request, exc: DatabaseServiceError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"error": "database_error", "detail": str(exc)},
        )

    # Mount static media files at /media/ pointing to data/storage/.
    media_mount = "/" + settings.media_url_prefix.strip("/")
    application.mount(
        media_mount,
        StaticFiles(directory=str(settings.storage_dir), check_dir=False),
        name="media",
    )

    application.include_router(health_router)
    application.include_router(inspections_router)
    application.include_router(rules_router)

    return application


app = create_app()
