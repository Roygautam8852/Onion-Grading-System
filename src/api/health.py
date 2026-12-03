"""Health and readiness check endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from src.api.dependencies import (
    detect_teammate_modules,
    get_app_settings,
    get_db_session,
    get_image_store,
)
from src.api.schemas import HealthResponse
from src.config import Settings
from src.storage.image_store import ImageStore

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Check backend, database, storage, and teammate module readiness",
)
def health_check(
    db: Session = Depends(get_db_session),
    image_store: ImageStore = Depends(get_image_store),
    settings: Settings = Depends(get_app_settings),
) -> HealthResponse:
    """Return service health along with actual availability of teammate modules."""
    db_status = "connected"
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        db_status = "error"

    storage_status = "ready" if image_store.storage_root.is_dir() else "missing"
    overall_status = "ok" if db_status == "connected" and storage_status == "ready" else "degraded"

    return HealthResponse(
        status=overall_status,
        app_name=settings.app_name,
        version="0.1.0",
        database=db_status,
        storage=storage_status,
        pipeline_modules=detect_teammate_modules(),
    )
