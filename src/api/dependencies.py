"""FastAPI dependency providers and clean interfaces for teammate pipeline modules.

Round 1 database and storage services are reused directly here. Teammate AI,
calibration, grading, and PDF modules are represented via explicit Protocols so
endpoints remain testable with mocks and report unavailable modules honestly.
"""

from __future__ import annotations

import importlib.util
import json
from collections.abc import Generator
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from sqlalchemy.orm import Session

from src.config import BASE_DIR, Settings, get_settings
from src.database.connection import get_db
from src.database.db_service import get_active_grading_config
from src.storage.image_store import ImageStore

# Default grading rules matching GRADING_RULES.md (used only when neither
# GradingConfig in DB nor src/grading/grading_rules.json is present yet).
DEFAULT_GRADING_RULES: dict[str, Any] = {
    "rule_version": "v1.2.0-2026",
    "standard_authority": "ICAR-DOGR / Ministry of Consumer Affairs",
    "size_thresholds_mm": {
        "grade_a_min_diameter": 45.0,
        "grade_b_min_diameter": 35.0,
        "undersized_max_diameter": 35.0,
    },
    "tolerances": {
        "max_allowed_urs_pct_for_acceptance": 10.0,
        "max_allowed_urs_pct_for_conditional": 20.0,
    },
    "defect_severity_mapping": {
        "Healthy": "PASS",
        "Damaged": "REJECT",
        "Rotten": "REJECT",
        "Sprouted": "REJECT",
    },
}

TEAMMATE_MODULE_PATHS: dict[str, str] = {
    "yolo_detector": "src.ai.yolo_detector",
    "calibrator": "src.calibration.calibrator",
    "size_estimator": "src.calibration.size_estimator",
    "grading_engine": "src.grading.grading_engine",
    "pdf_generator": "src.reports.pdf_generator",
}

LOW_CONFIDENCE_THRESHOLD = 0.70


class PipelineUnavailableError(RuntimeError):
    """Raised when one or more required teammate pipeline modules are missing."""

    def __init__(self, message: str, missing_modules: list[str]) -> None:
        super().__init__(message)
        self.message = message
        self.missing_modules = missing_modules


@dataclass(frozen=True, slots=True)
class DetectedBulbData:
    """Clean contract for one detected & measured bulb from vision + calibration."""

    bulb_index: int
    condition_class: str
    confidence: float
    diameter_mm: float
    bbox_json: list[float] | dict[str, Any] | None = None
    mask_polygon_json: list[Any] | None = None
    crop_bytes: bytes | None = None
    crop_filename: str | None = None


@dataclass(frozen=True, slots=True)
class VisionPipelineResult:
    """Output contract returned by the vision + calibration pipeline."""

    bulbs: list[DetectedBulbData] = field(default_factory=list)
    annotated_image_bytes: bytes | None = None
    annotated_filename: str | None = None
    pixels_per_mm: float | None = None
    calibration_method: str | None = None
    model_version: str | None = None
    is_mock: bool = False


@dataclass(frozen=True, slots=True)
class LotGradingResult:
    """Aggregated lot grading counts and verdict."""

    total_count: int
    grade_a_count: int
    grade_b_count: int
    urs_count: int
    lot_verdict: str
    average_diameter: float | None
    grading_source: str


@runtime_checkable
class VisionPipelineProtocol(Protocol):
    """Interface that Ameg's YOLO + Bablu's Calibration modules will satisfy."""

    def run_inspection(
        self,
        *,
        image_bytes: bytes,
        filename: str,
    ) -> VisionPipelineResult:
        """Detect onion bulbs, classify defects, and estimate diameters in mm."""


@runtime_checkable
class GradingEngineProtocol(Protocol):
    """Interface that Chethan's ``grading_engine.py`` will satisfy."""

    def grade_bulb(
        self,
        *,
        condition_class: str,
        diameter_mm: float,
        rules: dict[str, Any],
    ) -> str:
        """Return 'Grade A', 'Grade B', or 'URS' for a single bulb."""

    def evaluate_lot(
        self,
        *,
        grades: list[str],
        diameters_mm: list[float],
        rules: dict[str, Any],
    ) -> LotGradingResult:
        """Compute lot counts, average diameter, and overall lot verdict."""


@runtime_checkable
class ReportGeneratorProtocol(Protocol):
    """Interface that Chethan's ``pdf_generator.py`` will satisfy."""

    def generate_inspection_pdf(
        self,
        *,
        inspection_data: dict[str, Any],
    ) -> bytes:
        """Compile and return the raw bytes of the official PDF certificate."""


def detect_teammate_modules() -> dict[str, bool]:
    """Check which teammate Python modules currently exist on the import path."""
    availability: dict[str, bool] = {}
    for key, dotted_path in TEAMMATE_MODULE_PATHS.items():
        try:
            availability[key] = importlib.util.find_spec(dotted_path) is not None
        except (ModuleNotFoundError, ValueError):
            availability[key] = False
    return availability


class DocumentedRuleGradingEvaluator:
    """Evaluates bulb grades and lot verdicts strictly from documented rules JSON.

    Used for summary recalculation during human-review overrides when Chethan's
    external ``src.grading.grading_engine`` module is not yet present.
    """

    def grade_bulb(
        self,
        *,
        condition_class: str,
        diameter_mm: float,
        rules: dict[str, Any],
    ) -> str:
        severity_map = rules.get("defect_severity_mapping", {})
        thresholds = rules.get("size_thresholds_mm", {})
        grade_a_min = float(thresholds.get("grade_a_min_diameter", 45.0))
        grade_b_min = float(thresholds.get("grade_b_min_diameter", 35.0))

        condition_status = severity_map.get(condition_class, "REJECT")
        if condition_status != "PASS":
            return "URS"
        if diameter_mm >= grade_a_min:
            return "Grade A"
        if diameter_mm >= grade_b_min:
            return "Grade B"
        return "URS"

    def evaluate_lot(
        self,
        *,
        grades: list[str],
        diameters_mm: list[float],
        rules: dict[str, Any],
    ) -> LotGradingResult:
        total = len(grades)
        grade_a_count = sum(1 for g in grades if g == "Grade A")
        grade_b_count = sum(1 for g in grades if g == "Grade B")
        urs_count = sum(1 for g in grades if g == "URS")
        avg_diameter = (
            round(sum(diameters_mm) / len(diameters_mm), 2) if diameters_mm else None
        )

        if total == 0:
            verdict = "PENDING"
        else:
            tolerances = rules.get("tolerances", {})
            max_accept = float(tolerances.get("max_allowed_urs_pct_for_acceptance", 10.0))
            max_cond = float(tolerances.get("max_allowed_urs_pct_for_conditional", 20.0))
            urs_pct = (urs_count / total) * 100.0
            if urs_pct <= max_accept:
                verdict = "ACCEPTED"
            elif urs_pct <= max_cond:
                verdict = "CONDITIONAL_ACCEPTANCE"
            else:
                verdict = "REJECTED"

        return LotGradingResult(
            total_count=total,
            grade_a_count=grade_a_count,
            grade_b_count=grade_b_count,
            urs_count=urs_count,
            lot_verdict=verdict,
            average_diameter=avg_diameter,
            grading_source="documented_rules_evaluator",
        )


def get_app_settings() -> Settings:
    """Provide cached application settings."""
    return get_settings()


def get_db_session() -> Generator[Session, None, None]:
    """Provide a SQLAlchemy session from Round 1's connection module."""
    yield from get_db()


def get_image_store() -> ImageStore:
    """Provide an ImageStore rooted at the configured ``STORAGE_DIR``."""
    settings = get_settings()
    return ImageStore(
        storage_root=settings.storage_dir,
        media_url_prefix=settings.media_url_prefix,
        max_file_size_bytes=settings.max_upload_size_bytes,
    )


def get_vision_pipeline() -> VisionPipelineProtocol | None:
    """Return the wired AI + calibration pipeline if teammate modules exist, else ``None``.

    Tests can override this dependency via ``app.dependency_overrides[get_vision_pipeline]``.
    """
    availability = detect_teammate_modules()
    required = ["yolo_detector", "calibrator", "size_estimator"]
    if not all(availability[name] for name in required):
        return None
    # When teammate modules land, an adapter wiring them can be returned here.
    return None


def get_grading_engine() -> tuple[GradingEngineProtocol, str]:
    """Return an available grading engine and a label indicating its source."""
    availability = detect_teammate_modules()
    if availability.get("grading_engine"):
        # Placeholder hook for Chethan's future src.grading.grading_engine module.
        pass
    return DocumentedRuleGradingEvaluator(), "documented_rules_evaluator"


def get_report_generator() -> ReportGeneratorProtocol | None:
    """Return Chethan's PDF report generator if available, else ``None``.

    Tests can override this dependency via ``app.dependency_overrides[get_report_generator]``.
    """
    availability = detect_teammate_modules()
    if not availability.get("pdf_generator"):
        return None
    return None


def resolve_active_rules(db: Session) -> tuple[dict[str, Any], str, str, Any]:
    """Resolve active grading rules from DB, ``grading_rules.json``, or documented defaults.

    Returns ``(rules_dict, version, source, updated_at)``.
    """
    active_cfg = get_active_grading_config(db)
    if active_cfg is not None:
        return (
            deepcopy(active_cfg.rules_json),
            active_cfg.version,
            "database",
            active_cfg.created_at,
        )

    rules_file: Path = BASE_DIR / "src" / "grading" / "grading_rules.json"
    if rules_file.is_file():
        with rules_file.open("r", encoding="utf-8") as fh:
            loaded = json.load(fh)
        return (
            loaded,
            str(loaded.get("rule_version", "file-default")),
            "grading_rules_json",
            None,
        )

    defaults = deepcopy(DEFAULT_GRADING_RULES)
    return defaults, defaults["rule_version"], "documented_defaults", None
