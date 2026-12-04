"""REST endpoints for inspecting and updating regulatory grading rules."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from src.api.dependencies import get_db_session, resolve_active_rules
from src.api.schemas import GradingRulesPayload, RulesResponse
from src.database.db_service import (
    RecordNotFoundError,
    create_grading_config,
    get_grading_config_by_version,
)

router = APIRouter(prefix="/api/rules", tags=["Grading Rules"])


@router.get(
    "",
    response_model=RulesResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the active onion grading thresholds and lot tolerances",
)
def get_rules(db: Session = Depends(get_db_session)) -> RulesResponse:
    """Return the active grading configuration from DB, JSON file, or documented defaults."""
    rules_dict, version, source, updated_at = resolve_active_rules(db)
    return RulesResponse(
        version=version,
        is_active=True,
        source=source,
        rules=GradingRulesPayload.model_validate(rules_dict),
        updated_at=updated_at,
    )


@router.put(
    "",
    response_model=RulesResponse,
    status_code=status.HTTP_200_OK,
    summary="Create and activate a new versioned grading rules configuration",
)
def update_rules(
    payload: GradingRulesPayload,
    db: Session = Depends(get_db_session),
) -> RulesResponse:
    """Persist a new active ``GradingConfig`` version in the database without restarting."""
    try:
        get_grading_config_by_version(db, payload.rule_version)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Grading rule version '{payload.rule_version}' already exists. "
                "Provide a new rule_version string to preserve historical traceability."
            ),
        )
    except RecordNotFoundError:
        pass

    saved = create_grading_config(
        db,
        version=payload.rule_version,
        rules_json=payload.model_dump(),
        is_active=True,
    )
    return RulesResponse(
        version=saved.version,
        is_active=saved.is_active,
        source="database",
        rules=GradingRulesPayload.model_validate(saved.rules_json),
        updated_at=saved.created_at,
    )
