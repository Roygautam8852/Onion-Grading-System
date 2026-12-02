"""Reusable SQLAlchemy 2.x database service functions for OnionGrade AI."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from src.database.models import (
    AuditLog,
    BulbRecord,
    GradingConfig,
    ImageAsset,
    Inspection,
)
from src.storage.image_store import StoredAsset


class DatabaseServiceError(Exception):
    """Base exception for database service errors."""


class RecordNotFoundError(DatabaseServiceError, LookupError):
    """Raised when a requested database record does not exist."""


@dataclass(frozen=True, slots=True)
class PaginatedInspections:
    """Container for paginated inspection history queries."""

    items: list[Inspection]
    total: int
    page: int
    page_size: int
    total_pages: int


def _finalize_write(db: Session, instance: Any, *, commit: bool) -> Any:
    """Flush or commit the current transaction and refresh ``instance``."""
    try:
        if commit:
            db.commit()
        else:
            db.flush()
        db.refresh(instance)
        return instance
    except SQLAlchemyError as exc:
        db.rollback()
        raise DatabaseServiceError(f"Database operation failed: {exc}") from exc


def create_inspection(
    db: Session,
    *,
    lot_number: str,
    mandi_name: str,
    inspector_name: str,
    total_count: int = 0,
    grade_a_count: int = 0,
    grade_b_count: int = 0,
    urs_count: int = 0,
    lot_verdict: str = "PENDING",
    average_diameter: float | None = None,
    commit: bool = True,
) -> Inspection:
    """Create and persist a new ``Inspection`` session."""
    if not lot_number.strip() or not mandi_name.strip() or not inspector_name.strip():
        raise ValueError("lot_number, mandi_name, and inspector_name must be non-empty.")

    inspection = Inspection(
        lot_number=lot_number.strip(),
        mandi_name=mandi_name.strip(),
        inspector_name=inspector_name.strip(),
        total_count=total_count,
        grade_a_count=grade_a_count,
        grade_b_count=grade_b_count,
        urs_count=urs_count,
        lot_verdict=lot_verdict.strip(),
        average_diameter=average_diameter,
    )
    db.add(inspection)
    return _finalize_write(db, inspection, commit=commit)


def update_inspection_summary(
    db: Session,
    inspection_id: int,
    *,
    total_count: int,
    grade_a_count: int,
    grade_b_count: int,
    urs_count: int,
    lot_verdict: str,
    average_diameter: float | None,
    commit: bool = True,
) -> Inspection:
    """Update aggregate counts, verdict, and average diameter on an existing inspection."""
    inspection = get_inspection_by_id(db, inspection_id, include_relations=False)
    inspection.total_count = total_count
    inspection.grade_a_count = grade_a_count
    inspection.grade_b_count = grade_b_count
    inspection.urs_count = urs_count
    inspection.lot_verdict = lot_verdict.strip()
    inspection.average_diameter = average_diameter
    return _finalize_write(db, inspection, commit=commit)


def get_inspection_by_id(
    db: Session,
    inspection_id: int,
    *,
    include_relations: bool = True,
) -> Inspection:
    """Fetch a single ``Inspection`` by ID, raising ``RecordNotFoundError`` if missing."""
    stmt = select(Inspection).where(Inspection.id == inspection_id)
    if include_relations:
        stmt = stmt.options(
            selectinload(Inspection.bulbs),
            selectinload(Inspection.image_assets),
            selectinload(Inspection.audit_logs),
        )
    inspection = db.scalar(stmt)
    if inspection is None:
        raise RecordNotFoundError(f"Inspection with id={inspection_id} was not found.")
    return inspection


def list_inspections(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    lot_number: str | None = None,
    mandi_name: str | None = None,
    lot_verdict: str | None = None,
) -> PaginatedInspections:
    """Fetch paginated inspection history ordered newest-first, with optional filters."""
    if page < 1:
        raise ValueError("page must be >= 1.")
    if page_size < 1 or page_size > 200:
        raise ValueError("page_size must be between 1 and 200.")

    filters = []
    if lot_number:
        filters.append(Inspection.lot_number.ilike(f"%{lot_number.strip()}%"))
    if mandi_name:
        filters.append(Inspection.mandi_name.ilike(f"%{mandi_name.strip()}%"))
    if lot_verdict:
        filters.append(Inspection.lot_verdict == lot_verdict.strip())

    count_stmt = select(func.count(Inspection.id)).where(*filters)
    total = int(db.scalar(count_stmt) or 0)

    offset = (page - 1) * page_size
    items_stmt = (
        select(Inspection)
        .where(*filters)
        .order_by(Inspection.created_at.desc(), Inspection.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    items = list(db.scalars(items_stmt).all())
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    return PaginatedInspections(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def save_bulb_records(
    db: Session,
    inspection_id: int,
    bulbs: Iterable[Mapping[str, Any]],
    *,
    commit: bool = True,
) -> list[BulbRecord]:
    """Persist one or more ``BulbRecord`` rows linked to an existing inspection."""
    get_inspection_by_id(db, inspection_id, include_relations=False)

    created: list[BulbRecord] = []
    for item in bulbs:
        record = BulbRecord(
            inspection_id=inspection_id,
            bulb_index=int(item["bulb_index"]),
            condition_class=str(item["condition_class"]),
            confidence=float(item["confidence"]),
            diameter_mm=float(item["diameter_mm"]),
            grade=str(item["grade"]),
            bbox_json=item.get("bbox_json"),
            mask_polygon_json=item.get("mask_polygon_json"),
            is_flagged_for_review=bool(item.get("is_flagged_for_review", False)),
            inspector_override=item.get("inspector_override"),
            override_notes=item.get("override_notes"),
        )
        db.add(record)
        created.append(record)

    try:
        if commit:
            db.commit()
        else:
            db.flush()
        for record in created:
            db.refresh(record)
    except SQLAlchemyError as exc:
        db.rollback()
        raise DatabaseServiceError(f"Failed to save bulb records: {exc}") from exc

    return created


def save_image_asset(
    db: Session,
    inspection_id: int,
    *,
    asset: StoredAsset | None = None,
    asset_type: str | None = None,
    file_path: str | None = None,
    public_url: str | None = None,
    file_size_bytes: int | None = None,
    sha256_hash: str | None = None,
    commit: bool = True,
) -> ImageAsset:
    """Persist file metadata and SHA-256 checksum for an inspection asset (no BLOBs)."""
    get_inspection_by_id(db, inspection_id, include_relations=False)

    if asset is not None:
        resolved_type = asset.asset_type
        resolved_path = asset.file_path
        resolved_url = asset.public_url
        resolved_size = asset.file_size_bytes
        resolved_hash = asset.sha256_hash
    else:
        if (
            asset_type is None
            or file_path is None
            or public_url is None
            or file_size_bytes is None
            or sha256_hash is None
        ):
            raise ValueError(
                "Provide either `asset` (StoredAsset) or all metadata fields "
                "(asset_type, file_path, public_url, file_size_bytes, sha256_hash)."
            )
        resolved_type = asset_type
        resolved_path = file_path
        resolved_url = public_url
        resolved_size = file_size_bytes
        resolved_hash = sha256_hash

    image_asset = ImageAsset(
        inspection_id=inspection_id,
        asset_type=resolved_type,
        file_path=resolved_path,
        public_url=resolved_url,
        file_size_bytes=resolved_size,
        sha256_hash=resolved_hash,
    )
    db.add(image_asset)
    return _finalize_write(db, image_asset, commit=commit)


def record_audit_log(
    db: Session,
    *,
    inspection_id: int,
    actor: str,
    new_value: str,
    old_value: str | None = None,
    bulb_record_id: int | None = None,
    reason: str | None = None,
    commit: bool = True,
) -> AuditLog:
    """Create an immutable ``AuditLog`` entry for an inspection or bulb change."""
    if not actor.strip() or not new_value.strip():
        raise ValueError("actor and new_value must be non-empty.")

    get_inspection_by_id(db, inspection_id, include_relations=False)

    if bulb_record_id is not None:
        bulb = db.scalar(
            select(BulbRecord).where(
                BulbRecord.id == bulb_record_id,
                BulbRecord.inspection_id == inspection_id,
            )
        )
        if bulb is None:
            raise RecordNotFoundError(
                f"BulbRecord id={bulb_record_id} not found for inspection_id={inspection_id}."
            )

    entry = AuditLog(
        inspection_id=inspection_id,
        bulb_record_id=bulb_record_id,
        actor=actor.strip(),
        old_value=old_value,
        new_value=new_value.strip(),
        reason=reason,
    )
    db.add(entry)
    return _finalize_write(db, entry, commit=commit)


def create_grading_config(
    db: Session,
    *,
    version: str,
    rules_json: dict[str, Any],
    is_active: bool = True,
) -> GradingConfig:
    """Save a versioned grading rule configuration, optionally activating it."""
    if not version.strip():
        raise ValueError("version must be non-empty.")

    try:
        if is_active:
            db.execute(update(GradingConfig).values(is_active=False))

        config = GradingConfig(
            version=version.strip(),
            rules_json=rules_json,
            is_active=is_active,
        )
        db.add(config)
        db.commit()
        db.refresh(config)
        return config
    except SQLAlchemyError as exc:
        db.rollback()
        raise DatabaseServiceError(f"Failed to create grading config: {exc}") from exc


def get_active_grading_config(db: Session) -> GradingConfig | None:
    """Return the currently active ``GradingConfig``, or ``None`` if none is active."""
    stmt = (
        select(GradingConfig)
        .where(GradingConfig.is_active.is_(True))
        .order_by(GradingConfig.created_at.desc(), GradingConfig.id.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def get_grading_config_by_version(db: Session, version: str) -> GradingConfig:
    """Fetch a ``GradingConfig`` by its unique version string."""
    config = db.scalar(select(GradingConfig).where(GradingConfig.version == version.strip()))
    if config is None:
        raise RecordNotFoundError(f"GradingConfig version '{version}' was not found.")
    return config


def list_grading_configs(db: Session) -> list[GradingConfig]:
    """Return all stored grading configurations ordered newest-first."""
    stmt = select(GradingConfig).order_by(GradingConfig.created_at.desc(), GradingConfig.id.desc())
    return list(db.scalars(stmt).all())


def activate_grading_config(db: Session, version: str) -> GradingConfig:
    """Mark the specified configuration version as active and deactivate all others."""
    config = get_grading_config_by_version(db, version)
    try:
        db.execute(update(GradingConfig).values(is_active=False))
        config.is_active = True
        db.commit()
        db.refresh(config)
        return config
    except SQLAlchemyError as exc:
        db.rollback()
        raise DatabaseServiceError(f"Failed to activate grading config: {exc}") from exc
