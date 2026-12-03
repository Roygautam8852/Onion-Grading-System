"""SQLAlchemy 2.x relational ORM models for OnionGrade AI.

Image binaries and PDF files are never stored in SQL tables; instead,
``ImageAsset`` stores disk paths, public URLs, sizes, and SHA-256 checksums.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.connection import Base


def _utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Inspection(Base):
    """Represents a single onion lot inspection session."""

    __tablename__ = "inspections"
    __table_args__ = (
        CheckConstraint("total_count >= 0", name="ck_inspections_total_count_non_negative"),
        CheckConstraint("grade_a_count >= 0", name="ck_inspections_grade_a_non_negative"),
        CheckConstraint("grade_b_count >= 0", name="ck_inspections_grade_b_non_negative"),
        CheckConstraint("urs_count >= 0", name="ck_inspections_urs_non_negative"),
        CheckConstraint(
            "average_diameter IS NULL OR average_diameter >= 0.0",
            name="ck_inspections_avg_diameter_non_negative",
        ),
        Index("ix_inspections_mandi_created", "mandi_name", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lot_number: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    mandi_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    inspector_name: Mapped[str] = mapped_column(String(120), nullable=False)

    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    grade_a_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    grade_b_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    urs_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lot_verdict: Mapped[str] = mapped_column(String(50), nullable=False, default="PENDING", index=True)
    average_diameter: Mapped[float | None] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # Relationships
    bulbs: Mapped[list["BulbRecord"]] = relationship(
        back_populates="inspection",
        cascade="all, delete-orphan",
        order_by="BulbRecord.bulb_index",
    )
    image_assets: Mapped[list["ImageAsset"]] = relationship(
        back_populates="inspection",
        cascade="all, delete-orphan",
        order_by="ImageAsset.id",
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        back_populates="inspection",
        cascade="all, delete-orphan",
        order_by="AuditLog.created_at",
    )


class BulbRecord(Base):
    """Stores measurements, segmentation geometry, and grading for one onion bulb."""

    __tablename__ = "bulb_records"
    __table_args__ = (
        UniqueConstraint("inspection_id", "bulb_index", name="uq_bulb_inspection_index"),
        CheckConstraint("bulb_index >= 0", name="ck_bulb_index_non_negative"),
        CheckConstraint("confidence >= 0.0 AND confidence <= 1.0", name="ck_bulb_confidence_range"),
        CheckConstraint("diameter_mm >= 0.0", name="ck_bulb_diameter_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    inspection_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("inspections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    bulb_index: Mapped[int] = mapped_column(Integer, nullable=False)
    condition_class: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    diameter_mm: Mapped[float] = mapped_column(Float, nullable=False)
    grade: Mapped[str] = mapped_column(String(30), nullable=False, index=True)

    bbox_json: Mapped[list[float] | dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    mask_polygon_json: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)

    is_flagged_for_review: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        index=True,
    )
    inspector_override: Mapped[str | None] = mapped_column(String(50), nullable=True)
    override_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    inspection: Mapped["Inspection"] = relationship(back_populates="bulbs")
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="bulb_record")


class ImageAsset(Base):
    """Tracks stored images and PDFs on disk along with SHA-256 integrity hashes."""

    __tablename__ = "image_assets"
    __table_args__ = (
        CheckConstraint("file_size_bytes >= 0", name="ck_image_asset_size_non_negative"),
        CheckConstraint("length(sha256_hash) = 64", name="ck_image_asset_sha256_length"),
        Index("ix_image_assets_inspection_type", "inspection_id", "asset_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    inspection_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("inspections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    asset_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    public_url: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    inspection: Mapped["Inspection"] = relationship(back_populates="image_assets")


class AuditLog(Base):
    """Records immutable audit entries for inspector overrides and grading changes."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_inspection_created", "inspection_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    inspection_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("inspections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    bulb_record_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("bulb_records.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    actor: Mapped[str] = mapped_column(String(120), nullable=False)
    old_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    new_value: Mapped[str] = mapped_column(String(255), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # Relationships
    inspection: Mapped["Inspection"] = relationship(back_populates="audit_logs")
    bulb_record: Mapped["BulbRecord | None"] = relationship(back_populates="audit_logs")


class GradingConfig(Base):
    """Stores versioned regulatory grading rules JSON for compliance traceability."""

    __tablename__ = "grading_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    rules_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        nullable=False,
    )
