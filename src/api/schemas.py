"""Pydantic v2 request and response schemas for the OnionGrade AI REST API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ConditionClass = Literal["Healthy", "Damaged", "Rotten", "Sprouted"]


class HealthResponse(BaseModel):
    """Response payload for ``GET /health``."""

    status: str
    app_name: str
    version: str
    database: str
    storage: str
    pipeline_modules: dict[str, bool]


class BulbRecordResponse(BaseModel):
    """Serialized representation of a single detected onion bulb."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    inspection_id: int
    bulb_index: int
    condition_class: str
    confidence: float
    diameter_mm: float
    grade: str
    bbox_json: list[float] | dict[str, Any] | None = None
    mask_polygon_json: list[Any] | None = None
    is_flagged_for_review: bool
    inspector_override: str | None = None
    override_notes: str | None = None


class ImageAssetResponse(BaseModel):
    """Serialized metadata for a stored image or PDF asset (no binary data)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    inspection_id: int
    asset_type: str
    file_path: str
    public_url: str
    file_size_bytes: int
    sha256_hash: str
    created_at: datetime


class AuditLogResponse(BaseModel):
    """Serialized audit trail entry for an inspection or bulb override."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    inspection_id: int
    bulb_record_id: int | None = None
    actor: str
    old_value: str | None = None
    new_value: str
    reason: str | None = None
    created_at: datetime


class InspectionSummaryResponse(BaseModel):
    """Summary fields for an inspection lot (used in history lists)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    lot_number: str
    mandi_name: str
    inspector_name: str
    total_count: int
    grade_a_count: int
    grade_b_count: int
    urs_count: int
    lot_verdict: str
    average_diameter: float | None = None
    created_at: datetime


class InspectionDetailResponse(InspectionSummaryResponse):
    """Full inspection detail including bulbs, media assets, and audit logs."""

    bulbs: list[BulbRecordResponse] = Field(default_factory=list)
    image_assets: list[ImageAssetResponse] = Field(default_factory=list)
    audit_logs: list[AuditLogResponse] = Field(default_factory=list)
    pipeline_mode: str = "stored"


class PaginatedInspectionsResponse(BaseModel):
    """Paginated response wrapper for ``GET /api/inspections``."""

    items: list[InspectionSummaryResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class WebcamInspectionRequest(BaseModel):
    """JSON payload accepted by ``POST /api/inspect/webcam``."""

    lot_number: str = Field(..., min_length=1, max_length=100)
    mandi_name: str = Field(..., min_length=1, max_length=150)
    inspector_name: str = Field(..., min_length=1, max_length=120)
    image_base64: str = Field(..., min_length=1)
    filename: str = Field(default="webcam_capture.jpg", min_length=1, max_length=255)


class OverrideRequest(BaseModel):
    """Human-in-the-loop override request for ``POST /api/inspections/{id}/override``."""

    bulb_record_id: int = Field(..., ge=1)
    new_condition_class: ConditionClass
    actor: str = Field(..., min_length=1, max_length=120)
    reason: str = Field(..., min_length=1, max_length=1000)


class OverrideResponse(BaseModel):
    """Response returned after applying a human-review override."""

    inspection: InspectionDetailResponse
    audit_log: AuditLogResponse
    grading_source: str


class SizeThresholdsSchema(BaseModel):
    """Size cutoffs in millimeters."""

    grade_a_min_diameter: float = Field(..., gt=0)
    grade_b_min_diameter: float = Field(..., gt=0)
    undersized_max_diameter: float = Field(..., gt=0)

    @model_validator(mode="after")
    def validate_thresholds(self) -> "SizeThresholdsSchema":
        if self.grade_a_min_diameter < self.grade_b_min_diameter:
            raise ValueError("grade_a_min_diameter must be >= grade_b_min_diameter.")
        return self


class TolerancesSchema(BaseModel):
    """Lot-level URS percentage tolerances."""

    max_allowed_urs_pct_for_acceptance: float = Field(..., ge=0.0, le=100.0)
    max_allowed_urs_pct_for_conditional: float = Field(..., ge=0.0, le=100.0)

    @model_validator(mode="after")
    def validate_tolerances(self) -> "TolerancesSchema":
        if self.max_allowed_urs_pct_for_conditional < self.max_allowed_urs_pct_for_acceptance:
            raise ValueError(
                "max_allowed_urs_pct_for_conditional must be >= max_allowed_urs_pct_for_acceptance."
            )
        return self


class GradingRulesPayload(BaseModel):
    """Schema matching the documented ``grading_rules.json`` structure."""

    rule_version: str = Field(..., min_length=1, max_length=64)
    standard_authority: str = Field(
        default="ICAR-DOGR / Ministry of Consumer Affairs",
        min_length=1,
        max_length=200,
    )
    size_thresholds_mm: SizeThresholdsSchema
    tolerances: TolerancesSchema
    defect_severity_mapping: dict[str, Literal["PASS", "REJECT"]]


class RulesResponse(BaseModel):
    """Response returned by ``GET /api/rules`` and ``PUT /api/rules``."""

    version: str
    is_active: bool
    source: str
    rules: GradingRulesPayload
    updated_at: datetime | None = None
