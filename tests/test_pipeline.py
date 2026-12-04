"""End-to-end backend pipeline tests using explicitly mocked AI and PDF dependencies.

NOTE: These tests validate FastAPI orchestration, SQLAlchemy persistence,
SHA-256 disk storage, human-review overrides, and error rollback behavior using
explicit mock implementations. They are NOT evidence of real YOLO model
accuracy, OpenCV calibration, or genuine computer-vision integration.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from src.api.dependencies import (
    DetectedBulbData,
    VisionPipelineResult,
    get_image_store,
    get_report_generator,
    get_vision_pipeline,
)
from src.config import get_settings
from src.database.connection import get_session_factory, reset_engine
from src.main import create_app
from src.storage.image_store import ImageStore, StorageError


class ExplicitMockVisionPipeline:
    """Mock VisionPipelineProtocol for backend flow testing (NOT real AI inference)."""

    def run_inspection(self, *, image_bytes: bytes, filename: str) -> VisionPipelineResult:
        return VisionPipelineResult(
            bulbs=[
                DetectedBulbData(
                    bulb_index=0,
                    condition_class="Healthy",
                    confidence=0.96,
                    diameter_mm=52.0,
                    bbox_json=[10, 15, 110, 115],
                    mask_polygon_json=[[10, 15], [110, 15], [110, 115]],
                ),
                DetectedBulbData(
                    bulb_index=1,
                    condition_class="Healthy",
                    confidence=0.88,
                    diameter_mm=40.0,  # Grade B (35 <= d < 45)
                    bbox_json=[130, 15, 220, 105],
                    mask_polygon_json=[[130, 15], [220, 15], [220, 105]],
                ),
                DetectedBulbData(
                    bulb_index=2,
                    condition_class="Damaged",
                    confidence=0.63,  # < 0.70 -> flagged for human review
                    diameter_mm=47.5,
                    bbox_json=[240, 20, 340, 120],
                    mask_polygon_json=[[240, 20], [340, 20], [340, 120]],
                    crop_bytes=b"\xff\xd8\xff\xe0mock-crop-jpeg",
                    crop_filename="bulb_2_crop.jpg",
                ),
            ],
            annotated_image_bytes=b"\x89PNG\r\n\x1a\nmock-annotated-png",
            annotated_filename=f"annotated_{Path(filename).stem}.png",
            pixels_per_mm=4.2,
            calibration_method="mock",
            model_version="mock-pipeline-v0",
            is_mock=True,
        )


class ExplicitMockReportGenerator:
    """Mock ReportGeneratorProtocol for backend PDF flow testing (NOT real ReportLab)."""

    def generate_inspection_pdf(self, *, inspection_data: dict[str, Any]) -> bytes:
        lot = inspection_data["lot_number"]
        verdict = inspection_data["lot_verdict"]
        return f"%PDF-1.4\n% MOCK TEST REPORT lot={lot} verdict={verdict}\n%%EOF".encode("utf-8")


@pytest.fixture()
def pipeline_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Provide an isolated FastAPI TestClient, DB session factory, and storage path."""
    db_path = tmp_path / "pipeline_test.db"
    storage_path = tmp_path / "storage"

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("STORAGE_DIR", str(storage_path))
    get_settings.cache_clear()
    reset_engine()

    app = create_app()
    with TestClient(app) as client:
        yield client, app, storage_path

    app.dependency_overrides.clear()
    reset_engine()
    get_settings.cache_clear()


def _make_image_bytes(image_format: str = "JPEG", size: tuple[int, int] = (32, 32)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, color=(175, 65, 65)).save(buf, format=image_format)
    return buf.getvalue()


def _count_files(storage_root: Path) -> int:
    return sum(1 for p in storage_root.rglob("*") if p.is_file())


def _count_rows(table_name: str) -> int:
    session = get_session_factory()()
    try:
        return int(session.execute(text(f"SELECT COUNT(*) FROM {table_name}")).scalar_one())
    finally:
        session.close()


def test_mock_end_to_end_backend_pipeline_flow(pipeline_env) -> None:
    """MOCK TEST: Exercise upload -> DB/storage -> history -> detail -> override -> PDF."""
    client, app, storage_path = pipeline_env
    app.dependency_overrides[get_vision_pipeline] = lambda: ExplicitMockVisionPipeline()
    app.dependency_overrides[get_report_generator] = lambda: ExplicitMockReportGenerator()

    # 1-4. Submit genuine JPEG test image through mocked vision pipeline and persist assets/records.
    jpeg_payload = _make_image_bytes("JPEG")
    create_resp = client.post(
        "/api/inspect/upload",
        data={
            "lot_number": "LOT-E2E-001",
            "mandi_name": "Lasalgaon APMC",
            "inspector_name": "Rithvik Teja",
        },
        files={"file": ("lot_batch.jpg", jpeg_payload, "image/jpeg")},
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["pipeline_mode"] == "mock"
    assert created["total_count"] == 3
    assert created["grade_a_count"] == 1
    assert created["grade_b_count"] == 1
    assert created["urs_count"] == 1
    assert created["lot_verdict"] == "REJECTED"  # 1/3 = 33.3% URS > 20%
    assert len(created["bulbs"]) == 3
    assert created["bulbs"][2]["is_flagged_for_review"] is True
    assert len(created["image_assets"]) == 3  # original + annotated + crop

    # Verify every stored file passes SHA-256 integrity verification on disk.
    store = ImageStore(storage_root=storage_path)
    for asset in created["image_assets"]:
        assert store.verify_integrity(asset["file_path"], asset["sha256_hash"]) is True

    inspection_id = created["id"]

    # 5. Retrieve inspection history.
    history_resp = client.get("/api/inspections?page=1&page_size=10")
    assert history_resp.status_code == 200
    history = history_resp.json()
    assert history["total"] == 1
    assert history["items"][0]["id"] == inspection_id

    # 6. Retrieve full inspection details.
    detail_resp = client.get(f"/api/inspections/{inspection_id}")
    assert detail_resp.status_code == 200
    assert len(detail_resp.json()["bulbs"]) == 3

    # 7-9. Submit human-review override and verify updated grade, summary, and AuditLog.
    flagged_bulb_id = created["bulbs"][2]["id"]
    override_resp = client.post(
        f"/api/inspections/{inspection_id}/override",
        json={
            "bulb_record_id": flagged_bulb_id,
            "new_condition_class": "Healthy",
            "actor": "Inspector-Lead",
            "reason": "Dry outer scale crease, flesh is intact",
        },
    )
    assert override_resp.status_code == 200
    overridden = override_resp.json()
    assert overridden["audit_log"]["old_value"] == "Damaged"
    assert overridden["audit_log"]["new_value"] == "Healthy"
    assert overridden["audit_log"]["reason"] == "Dry outer scale crease, flesh is intact"
    assert overridden["audit_log"]["bulb_record_id"] == flagged_bulb_id

    updated_lot = overridden["inspection"]
    assert updated_lot["grade_a_count"] == 2
    assert updated_lot["grade_b_count"] == 1
    assert updated_lot["urs_count"] == 0
    assert updated_lot["lot_verdict"] == "ACCEPTED"
    assert updated_lot["bulbs"][2]["grade"] == "Grade A"
    assert updated_lot["bulbs"][2]["inspector_override"] == "Healthy"
    assert len(updated_lot["audit_logs"]) == 1

    # 10. Generate and retrieve test PDF through mocked report generator.
    pdf_resp = client.get(f"/api/inspections/{inspection_id}/report")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert b"verdict=ACCEPTED" in pdf_resp.content

    # Confirm PDF asset metadata + SHA-256 were saved to SQLite.
    after_pdf = client.get(f"/api/inspections/{inspection_id}").json()
    pdf_assets = [a for a in after_pdf["image_assets"] if a["asset_type"] == "report_pdf"]
    assert len(pdf_assets) == 1
    assert store.verify_integrity(pdf_assets[0]["file_path"], pdf_assets[0]["sha256_hash"]) is True


def test_corrupted_empty_and_missing_pipeline_leave_no_artifacts(pipeline_env) -> None:
    """Corrupted, truncated, mismatched, empty files, and missing AI modules leave zero artifacts."""
    client, app, storage_path = pipeline_env

    # Missing pipeline modules -> 503.
    missing_resp = client.post(
        "/api/inspect/upload",
        data={"lot_number": "LOT-MISS", "mandi_name": "Nashik", "inspector_name": "Tester"},
        files={"file": ("valid.jpg", _make_image_bytes("JPEG"), "image/jpeg")},
    )
    assert missing_resp.status_code == 503
    assert _count_rows("inspections") == 0
    assert _count_files(storage_path) == 0

    app.dependency_overrides[get_vision_pipeline] = lambda: ExplicitMockVisionPipeline()

    # Corrupted image with a valid-looking JPEG header -> 422.
    corrupted_resp = client.post(
        "/api/inspect/upload",
        data={"lot_number": "LOT-CORR", "mandi_name": "Nashik", "inspector_name": "Tester"},
        files={"file": ("corrupted.jpg", b"\xff\xd8\xff\xe0not-a-valid-jpeg-stream", "image/jpeg")},
    )
    assert corrupted_resp.status_code == 422
    assert _count_rows("inspections") == 0
    assert _count_files(storage_path) == 0

    # Truncated PNG image -> 422.
    valid_png = _make_image_bytes("PNG")
    truncated_resp = client.post(
        "/api/inspect/upload",
        data={"lot_number": "LOT-TRUNC", "mandi_name": "Nashik", "inspector_name": "Tester"},
        files={"file": ("truncated.png", valid_png[: len(valid_png) // 2], "image/png")},
    )
    assert truncated_resp.status_code == 422
    assert _count_rows("inspections") == 0
    assert _count_files(storage_path) == 0

    # PNG content uploaded with .jpg extension -> 422.
    mismatch_resp = client.post(
        "/api/inspect/upload",
        data={"lot_number": "LOT-MISMATCH", "mandi_name": "Nashik", "inspector_name": "Tester"},
        files={"file": ("mismatch.jpg", valid_png, "image/jpeg")},
    )
    assert mismatch_resp.status_code == 422
    assert _count_rows("inspections") == 0
    assert _count_files(storage_path) == 0

    # Empty upload -> 422.
    empty_resp = client.post(
        "/api/inspect/upload",
        data={"lot_number": "LOT-EMPTY", "mandi_name": "Nashik", "inspector_name": "Tester"},
        files={"file": ("empty.jpg", b"", "image/jpeg")},
    )
    assert empty_resp.status_code == 422
    assert _count_rows("inspections") == 0
    assert _count_files(storage_path) == 0


def test_invalid_ids_and_invalid_override_values(pipeline_env) -> None:
    """Invalid inspection IDs, mismatched bulb IDs, and bad override payloads fail cleanly."""
    client, app, _ = pipeline_env
    app.dependency_overrides[get_vision_pipeline] = lambda: ExplicitMockVisionPipeline()

    first = client.post(
        "/api/inspect/upload",
        data={"lot_number": "LOT-1", "mandi_name": "Nashik", "inspector_name": "Tester"},
        files={"file": ("one.jpg", _make_image_bytes("JPEG"), "image/jpeg")},
    ).json()
    second = client.post(
        "/api/inspect/upload",
        data={"lot_number": "LOT-2", "mandi_name": "Nashik", "inspector_name": "Tester"},
        files={"file": ("two.jpg", _make_image_bytes("JPEG"), "image/jpeg")},
    ).json()

    assert client.get("/api/inspections/424242").status_code == 404

    # Bulb from inspection #2 cannot be overridden via inspection #1.
    cross_bulb = client.post(
        f"/api/inspections/{first['id']}/override",
        json={
            "bulb_record_id": second["bulbs"][0]["id"],
            "new_condition_class": "Healthy",
            "actor": "Tester",
            "reason": "Cross-inspection check",
        },
    )
    assert cross_bulb.status_code == 404

    # Invalid condition class -> 422.
    bad_class = client.post(
        f"/api/inspections/{first['id']}/override",
        json={
            "bulb_record_id": first["bulbs"][0]["id"],
            "new_condition_class": "UnknownClass",
            "actor": "Tester",
            "reason": "Invalid class",
        },
    )
    assert bad_class.status_code == 422

    # Whitespace-only reason -> 422.
    blank_reason = client.post(
        f"/api/inspections/{first['id']}/override",
        json={
            "bulb_record_id": first["bulbs"][0]["id"],
            "new_condition_class": "Healthy",
            "actor": "Tester",
            "reason": "   ",
        },
    )
    assert blank_reason.status_code == 422


def test_storage_failure_rolls_back_db_and_cleans_orphan_files(pipeline_env) -> None:
    """If saving annotated/crop media fails mid-request, DB rolls back and partial files are deleted."""
    client, app, storage_path = pipeline_env
    app.dependency_overrides[get_vision_pipeline] = lambda: ExplicitMockVisionPipeline()

    class FailingSecondSaveStore(ImageStore):
        def __init__(self, storage_root: Path) -> None:
            super().__init__(storage_root=storage_root)
            self._calls = 0

        def save_bytes(self, data: bytes, original_filename: str, asset_type: str = "original", prefix: str | None = None):
            self._calls += 1
            if self._calls >= 2:
                raise StorageError("Simulated disk failure while writing annotated image.")
            return super().save_bytes(data, original_filename, asset_type=asset_type, prefix=prefix)

    app.dependency_overrides[get_image_store] = lambda: FailingSecondSaveStore(storage_path)

    resp = client.post(
        "/api/inspect/upload",
        data={"lot_number": "LOT-DISK-ERR", "mandi_name": "Nashik", "inspector_name": "Tester"},
        files={"file": ("lot.jpg", _make_image_bytes("JPEG"), "image/jpeg")},
    )
    assert resp.status_code == 400
    assert _count_rows("inspections") == 0
    assert _count_rows("image_assets") == 0
    assert _count_rows("bulb_records") == 0
    # Original file written on call #1 must have been cleaned up.
    assert _count_files(storage_path) == 0


def test_database_failure_rolls_back_and_cleans_saved_files(
    pipeline_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If DB commit fails after saving files, DB rolls back and all saved files are removed."""
    client, app, storage_path = pipeline_env
    app.dependency_overrides[get_vision_pipeline] = lambda: ExplicitMockVisionPipeline()

    def _raise_db_error(*_args, **_kwargs):
        raise OperationalError("INSERT INTO bulb_records", {}, Exception("Simulated DB failure"))

    monkeypatch.setattr("src.api.inspections.save_bulb_records", _raise_db_error)

    resp = client.post(
        "/api/inspect/upload",
        data={"lot_number": "LOT-DB-ERR", "mandi_name": "Nashik", "inspector_name": "Tester"},
        files={"file": ("lot.jpg", _make_image_bytes("JPEG"), "image/jpeg")},
    )
    assert resp.status_code == 500
    assert _count_rows("inspections") == 0
    assert _count_rows("image_assets") == 0
    assert _count_rows("bulb_records") == 0
    assert _count_files(storage_path) == 0
