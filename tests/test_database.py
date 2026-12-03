"""Unit tests for SQLAlchemy 2.x database connection, models, and services."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from src.config import get_settings
from src.database.connection import (
    create_db_engine,
    get_session_factory,
    init_db,
)
from src.database.db_service import (
    DatabaseServiceError,
    RecordNotFoundError,
    activate_grading_config,
    create_grading_config,
    create_inspection,
    get_active_grading_config,
    get_inspection_by_id,
    list_grading_configs,
    list_inspections,
    record_audit_log,
    save_bulb_records,
    save_image_asset,
    update_inspection_summary,
)
from src.database.models import ImageAsset
from src.storage.image_store import ImageStore


@pytest.fixture()
def db_session(tmp_path: Path):
    """Provide an isolated temporary SQLite database session per test."""
    db_file = tmp_path / "test_onion_grade.db"
    engine = create_db_engine(database_url=f"sqlite:///{db_file.as_posix()}")
    init_db(engine)
    session_factory = get_session_factory(engine)
    session = session_factory()
    try:
        yield session, engine
    finally:
        session.close()
        engine.dispose()


def test_env_database_url_configuration(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """DATABASE_URL environment variable overrides the default SQLite path."""
    custom_db = tmp_path / "env_override.db"
    custom_url = f"sqlite:///{custom_db.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", custom_url)
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.database_url == custom_url
        engine = create_db_engine()
        try:
            assert str(engine.url) == custom_url
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()


def test_database_connection_and_table_creation(db_session) -> None:
    """Engine connects cleanly, enforces SQLite FK pragmas, and creates all 5 tables."""
    session, engine = db_session
    fk_enabled = session.execute(text("PRAGMA foreign_keys;")).scalar_one()
    assert fk_enabled == 1

    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    assert {
        "inspections",
        "bulb_records",
        "image_assets",
        "audit_logs",
        "grading_configs",
    }.issubset(table_names)

    # Confirm ImageAsset stores metadata only (no LargeBinary/BLOB column).
    asset_columns = {col["name"]: str(col["type"]).upper() for col in inspector.get_columns("image_assets")}
    assert "BLOB" not in " ".join(asset_columns.values())
    assert {"file_path", "public_url", "file_size_bytes", "sha256_hash"}.issubset(
        asset_columns.keys()
    )
    assert ImageAsset.__table__.columns["sha256_hash"].type.length == 64


def test_create_and_retrieve_inspection_with_relationships(
    db_session, tmp_path: Path
) -> None:
    """Create inspection with bulbs, image assets, and audit logs and verify relationships."""
    session, _ = db_session
    store = ImageStore(storage_root=tmp_path / "storage")
    stored = store.save_bytes(b"test-jpeg-payload", "batch_frame.jpg", asset_type="original")

    inspection = create_inspection(
        session,
        lot_number="LOT-2026-001",
        mandi_name="Lasalgaon APMC",
        inspector_name="Rithvik",
    )
    assert inspection.id is not None
    assert inspection.lot_verdict == "PENDING"

    bulbs = save_bulb_records(
        session,
        inspection.id,
        [
            {
                "bulb_index": 0,
                "condition_class": "Healthy",
                "confidence": 0.94,
                "diameter_mm": 48.5,
                "grade": "Grade A",
                "bbox_json": [10, 20, 110, 120],
                "mask_polygon_json": [[10, 20], [110, 20], [110, 120]],
                "is_flagged_for_review": False,
            },
            {
                "bulb_index": 1,
                "condition_class": "Damaged",
                "confidence": 0.62,
                "diameter_mm": 39.0,
                "grade": "URS",
                "bbox_json": [130, 25, 220, 115],
                "mask_polygon_json": [[130, 25], [220, 25], [220, 115]],
                "is_flagged_for_review": True,
                "inspector_override": None,
            },
        ],
    )
    assert len(bulbs) == 2

    asset = save_image_asset(session, inspection.id, asset=stored)
    assert asset.sha256_hash == stored.sha256_hash
    assert asset.file_size_bytes == stored.file_size_bytes

    audit = record_audit_log(
        session,
        inspection_id=inspection.id,
        bulb_record_id=bulbs[1].id,
        actor="Inspector-01",
        old_value="Damaged",
        new_value="Healthy",
        reason="Minor outer skin flake only",
    )
    assert audit.bulb_record_id == bulbs[1].id

    updated = update_inspection_summary(
        session,
        inspection.id,
        total_count=2,
        grade_a_count=1,
        grade_b_count=0,
        urs_count=1,
        lot_verdict="REJECTED",
        average_diameter=43.75,
    )
    assert updated.total_count == 2
    assert updated.lot_verdict == "REJECTED"

    fetched = get_inspection_by_id(session, inspection.id)
    assert len(fetched.bulbs) == 2
    assert [b.bulb_index for b in fetched.bulbs] == [0, 1]
    assert len(fetched.image_assets) == 1
    assert fetched.image_assets[0].public_url == stored.public_url
    assert len(fetched.audit_logs) == 1
    assert fetched.audit_logs[0].actor == "Inspector-01"


def test_paginated_history_and_filters(db_session) -> None:
    """Pagination returns correct page slices, totals, and filtered subsets."""
    session, _ = db_session
    for i in range(5):
        create_inspection(
            session,
            lot_number=f"LOT-{i:03d}",
            mandi_name="Lasalgaon" if i % 2 == 0 else "Pimpalgaon",
            inspector_name="Inspector A",
            lot_verdict="ACCEPTED" if i < 3 else "REJECTED",
        )

    page1 = list_inspections(session, page=1, page_size=2)
    assert page1.total == 5
    assert page1.total_pages == 3
    assert len(page1.items) == 2

    page3 = list_inspections(session, page=3, page_size=2)
    assert len(page3.items) == 1

    filtered = list_inspections(session, mandi_name="Lasalgaon", lot_verdict="ACCEPTED")
    assert filtered.total == 2
    assert all(item.mandi_name == "Lasalgaon" for item in filtered.items)


def test_grading_config_versioning_and_activation(db_session) -> None:
    """Creating or activating a grading config deactivates earlier active configs."""
    session, _ = db_session
    cfg1 = create_grading_config(
        session,
        version="v1.0.0",
        rules_json={"grade_a_min_diameter": 45.0},
        is_active=True,
    )
    cfg2 = create_grading_config(
        session,
        version="v1.1.0",
        rules_json={"grade_a_min_diameter": 48.0},
        is_active=True,
    )

    active = get_active_grading_config(session)
    assert active is not None
    assert active.version == "v1.1.0"

    session.refresh(cfg1)
    assert cfg1.is_active is False

    reactivated = activate_grading_config(session, "v1.0.0")
    assert reactivated.is_active is True
    session.refresh(cfg2)
    assert cfg2.is_active is False
    assert len(list_grading_configs(session)) == 2


def test_missing_record_and_constraint_errors(db_session) -> None:
    """Missing parents raise RecordNotFoundError and invalid constraints raise errors."""
    session, _ = db_session

    with pytest.raises(RecordNotFoundError):
        get_inspection_by_id(session, 9999)

    inspection = create_inspection(
        session,
        lot_number="LOT-ERR-1",
        mandi_name="Nashik",
        inspector_name="Tester",
    )

    with pytest.raises(DatabaseServiceError):
        save_bulb_records(
            session,
            inspection.id,
            [
                {
                    "bulb_index": 0,
                    "condition_class": "Healthy",
                    "confidence": 1.5,  # Violates confidence <= 1.0 check constraint
                    "diameter_mm": 40.0,
                    "grade": "Grade B",
                }
            ],
        )

    # Confirm cascade delete removes child rows cleanly.
    save_bulb_records(
        session,
        inspection.id,
        [
            {
                "bulb_index": 0,
                "condition_class": "Healthy",
                "confidence": 0.9,
                "diameter_mm": 46.0,
                "grade": "Grade A",
            }
        ],
    )
    session.delete(inspection)
    session.commit()
    remaining_bulbs = session.execute(text("SELECT COUNT(*) FROM bulb_records")).scalar_one()
    assert remaining_bulbs == 0
