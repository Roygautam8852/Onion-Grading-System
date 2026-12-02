"""API integration tests for FastAPI routes, validation, overrides, rules, and PDF reports."""

from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src.api.dependencies import (
    DetectedBulbData,
    VisionPipelineResult,
    get_report_generator,
    get_vision_pipeline,
)
from src.config import get_settings
from src.database.connection import reset_engine
from src.main import create_app


def make_test_image_bytes(image_format: str = "JPEG", size: tuple[int, int] = (32, 32)) -> bytes:
    """Create a genuine small image payload in memory using Pillow."""
    buf = BytesIO()
    img = Image.new("RGB", size, color=(180, 70, 70))
    img.save(buf, format=image_format)
    return buf.getvalue()


class MockVisionPipeline:
    """Explicit test mock satisfying VisionPipelineProtocol (never represents real AI)."""

    def __init__(self, bulbs: list[DetectedBulbData] | None = None) -> None:
        self._bulbs = bulbs or [
            DetectedBulbData(
                bulb_index=0,
                condition_class="Healthy",
                confidence=0.95,
                diameter_mm=50.0,
                bbox_json=[10, 10, 100, 100],
                mask_polygon_json=[[10, 10], [100, 10], [100, 100]],
            ),
            DetectedBulbData(
                bulb_index=1,
                condition_class="Rotten",
                confidence=0.61,
                diameter_mm=48.0,
                bbox_json=[120, 15, 210, 105],
                mask_polygon_json=[[120, 15], [210, 15], [210, 105]],
                crop_bytes=b"\xff\xd8\xff\xe0mock-crop-bytes",
                crop_filename="bulb_1_crop.jpg",
            ),
        ]

    def run_inspection(self, *, image_bytes: bytes, filename: str) -> VisionPipelineResult:
        return VisionPipelineResult(
            bulbs=self._bulbs,
            annotated_image_bytes=b"\x89PNG\r\n\x1a\nmock-annotated-overlay",
            annotated_filename=f"annotated_{Path(filename).stem}.png",
            pixels_per_mm=5.0,
            calibration_method="mock",
            model_version="mock-test-only",
            is_mock=True,
        )


class MockReportGenerator:
    """Explicit test mock satisfying ReportGeneratorProtocol."""

    def __init__(self) -> None:
        self.call_count = 0

    def generate_inspection_pdf(self, *, inspection_data: dict[str, Any]) -> bytes:
        self.call_count += 1
        lot = inspection_data.get("lot_number", "UNKNOWN")
        return f"%PDF-1.4\n% Mock PDF for {lot}\n%%EOF".encode("utf-8")


@pytest.fixture()
def api_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Create a FastAPI TestClient wired to isolated temp SQLite DB and storage."""
    db_path = tmp_path / "api_test.db"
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


def test_app_startup_docs_cors_and_health(api_client) -> None:
    """App starts cleanly, initializes DB/storage, serves Swagger /docs, CORS, and /health."""
    client, _, storage_path = api_client

    assert (storage_path / "images" / "uploads").is_dir()
    assert (storage_path / "reports").is_dir()

    health_resp = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert health_resp.status_code == 200
    assert health_resp.headers.get("access-control-allow-origin") == "http://localhost:5173"

    health_data = health_resp.json()
    assert health_data["status"] == "ok"
    assert health_data["database"] == "connected"
    assert health_data["storage"] == "ready"
    assert health_data["pipeline_modules"] == {
        "yolo_detector": False,
        "calibrator": False,
        "size_estimator": False,
        "grading_engine": False,
        "pdf_generator": False,
    }

    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200


def test_missing_pipeline_dependency_returns_503(api_client) -> None:
    """Upload and webcam endpoints honestly report 503 when AI/calibration modules are absent."""
    client, _, storage_path = api_client

    upload_resp = client.post(
        "/api/inspect/upload",
        data={
            "lot_number": "LOT-503",
            "mandi_name": "Lasalgaon",
            "inspector_name": "Rithvik",
        },
        files={"file": ("sample.jpg", make_test_image_bytes("JPEG"), "image/jpeg")},
    )
    assert upload_resp.status_code == 503
    body = upload_resp.json()
    assert body["error"] == "pipeline_unavailable"
    assert "src.ai.yolo_detector" in body["missing_modules"]
    assert list((storage_path / "images" / "uploads").iterdir()) == []

    encoded = base64.b64encode(make_test_image_bytes("JPEG")).decode("ascii")
    webcam_resp = client.post(
        "/api/inspect/webcam",
        json={
            "lot_number": "LOT-503-WC",
            "mandi_name": "Lasalgaon",
            "inspector_name": "Rithvik",
            "image_base64": f"data:image/jpeg;base64,{encoded}",
        },
    )
    assert webcam_resp.status_code == 503


def test_image_upload_validation_errors(api_client, monkeypatch: pytest.MonkeyPatch) -> None:
    """Invalid extensions, empty, corrupted, truncated, mismatched, and oversized uploads fail cleanly."""
    client, app, _ = api_client
    app.dependency_overrides[get_vision_pipeline] = lambda: MockVisionPipeline()

    bad_ext = client.post(
        "/api/inspect/upload",
        data={"lot_number": "L1", "mandi_name": "M1", "inspector_name": "I1"},
        files={"file": ("malware.exe", b"mz-bytes", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    empty_file = client.post(
        "/api/inspect/upload",
        data={"lot_number": "L1", "mandi_name": "M1", "inspector_name": "I1"},
        files={"file": ("empty.jpg", b"", "image/jpeg")},
    )
    assert empty_file.status_code == 422

    unsafe_name = client.post(
        "/api/inspect/upload",
        data={"lot_number": "L1", "mandi_name": "M1", "inspector_name": "I1"},
        files={"file": ("../escape.jpg", make_test_image_bytes("JPEG"), "image/jpeg")},
    )
    assert unsafe_name.status_code == 400

    blank_meta = client.post(
        "/api/inspect/upload",
        data={"lot_number": "   ", "mandi_name": "M1", "inspector_name": "I1"},
        files={"file": ("valid.jpg", make_test_image_bytes("JPEG"), "image/jpeg")},
    )
    assert blank_meta.status_code == 422

    corrupted_header = client.post(
        "/api/inspect/upload",
        data={"lot_number": "L1", "mandi_name": "M1", "inspector_name": "I1"},
        files={"file": ("fake.jpg", b"\xff\xd8\xff\xe0corrupted-not-a-real-jpeg", "image/jpeg")},
    )
    assert corrupted_header.status_code == 422

    real_jpeg = make_test_image_bytes("JPEG")
    truncated_jpeg = client.post(
        "/api/inspect/upload",
        data={"lot_number": "L1", "mandi_name": "M1", "inspector_name": "I1"},
        files={"file": ("truncated.jpg", real_jpeg[: len(real_jpeg) // 2], "image/jpeg")},
    )
    assert truncated_jpeg.status_code == 422

    png_as_jpg = client.post(
        "/api/inspect/upload",
        data={"lot_number": "L1", "mandi_name": "M1", "inspector_name": "I1"},
        files={"file": ("spoofed.jpg", make_test_image_bytes("PNG"), "image/jpeg")},
    )
    assert png_as_jpg.status_code == 422

    # Excessive image dimensions rejected with 422 before decoding pixel buffer.
    monkeypatch.setattr("src.api.inspections.MAX_IMAGE_WIDTH", 16)
    excessive_dims = client.post(
        "/api/inspect/upload",
        data={"lot_number": "L1", "mandi_name": "M1", "inspector_name": "I1"},
        files={"file": ("wide.png", make_test_image_bytes("PNG", size=(32, 32)), "image/png")},
    )
    assert excessive_dims.status_code == 422

    # Oversized upload rejected with 413.
    monkeypatch.setenv("MAX_UPLOAD_SIZE_BYTES", "100")
    get_settings.cache_clear()
    try:
        oversized = client.post(
            "/api/inspect/upload",
            data={"lot_number": "L1", "mandi_name": "M1", "inspector_name": "I1"},
            files={"file": ("big.png", make_test_image_bytes("PNG", size=(128, 128)), "image/png")},
        )
        assert oversized.status_code == 413
    finally:
        monkeypatch.delenv("MAX_UPLOAD_SIZE_BYTES", raising=False)
        get_settings.cache_clear()

    bad_b64 = client.post(
        "/api/inspect/webcam",
        json={
            "lot_number": "L1",
            "mandi_name": "M1",
            "inspector_name": "I1",
            "image_base64": "not-valid-base64!!!",
        },
    )
    assert bad_b64.status_code == 400


@pytest.mark.parametrize(
    ("filename", "image_format", "mime_type"),
    [
        ("lot_sample.jpg", "JPEG", "image/jpeg"),
        ("lot_sample.png", "PNG", "image/png"),
        ("lot_sample.webp", "WEBP", "image/webp"),
    ],
)
def test_valid_jpeg_png_webp_uploads(
    api_client, filename: str, image_format: str, mime_type: str
) -> None:
    """Genuine JPEG, PNG, and WEBP images pass Pillow decode validation and persist cleanly."""
    client, app, _ = api_client
    app.dependency_overrides[get_vision_pipeline] = lambda: MockVisionPipeline()

    payload = make_test_image_bytes(image_format)
    resp = client.post(
        "/api/inspect/upload",
        data={
            "lot_number": f"LOT-{image_format}",
            "mandi_name": "Lasalgaon",
            "inspector_name": "Rithvik",
        },
        files={"file": (filename, payload, mime_type)},
    )
    assert resp.status_code == 201
    assert resp.json()["pipeline_mode"] == "mock"


def test_inspection_create_retrieve_media_and_webcam(api_client) -> None:
    """Mocked pipeline persists original/annotated/crop assets, bulbs, and serves /media/."""
    client, app, _ = api_client
    app.dependency_overrides[get_vision_pipeline] = lambda: MockVisionPipeline()

    upload_bytes = make_test_image_bytes("JPEG")
    resp = client.post(
        "/api/inspect/upload",
        data={
            "lot_number": "LOT-2026-101",
            "mandi_name": "Lasalgaon APMC",
            "inspector_name": "Rithvik",
        },
        files={"file": ("batch.jpg", upload_bytes, "image/jpeg")},
    )
    assert resp.status_code == 201
    created = resp.json()
    assert created["pipeline_mode"] == "mock"
    assert created["total_count"] == 2
    assert created["grade_a_count"] == 1
    assert created["urs_count"] == 1
    assert created["lot_verdict"] == "REJECTED"  # 50% URS > 20%
    assert len(created["bulbs"]) == 2
    assert created["bulbs"][1]["is_flagged_for_review"] is True
    assert len(created["image_assets"]) == 3  # original + annotated + crop

    original_asset = next(a for a in created["image_assets"] if a["asset_type"] == "original")
    media_resp = client.get(original_asset["public_url"])
    assert media_resp.status_code == 200
    assert media_resp.content == upload_bytes

    detail_resp = client.get(f"/api/inspections/{created['id']}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["lot_number"] == "LOT-2026-101"

    # Also verify webcam JSON base64 input works end-to-end.
    encoded = base64.b64encode(make_test_image_bytes("JPEG")).decode("ascii")
    wc_resp = client.post(
        "/api/inspect/webcam",
        json={
            "lot_number": "LOT-WC-102",
            "mandi_name": "Pimpalgaon",
            "inspector_name": "Gautam",
            "image_base64": f"data:image/jpeg;base64,{encoded}",
        },
    )
    assert wc_resp.status_code == 201
    assert wc_resp.json()["lot_number"] == "LOT-WC-102"


def test_pagination_and_invalid_inspection_id(api_client) -> None:
    """Pagination slices results properly and missing inspection IDs return 404."""
    client, app, _ = api_client
    app.dependency_overrides[get_vision_pipeline] = lambda: MockVisionPipeline()

    for idx in range(3):
        res = client.post(
            "/api/inspect/upload",
            data={
                "lot_number": f"LOT-PG-{idx}",
                "mandi_name": "Lasalgaon" if idx < 2 else "Nashik",
                "inspector_name": "Inspector",
            },
            files={"file": (f"img_{idx}.jpg", make_test_image_bytes("JPEG"), "image/jpeg")},
        )
        assert res.status_code == 201

    p1 = client.get("/api/inspections?page=1&page_size=2")
    assert p1.status_code == 200
    assert p1.json()["total"] == 3
    assert p1.json()["total_pages"] == 2
    assert len(p1.json()["items"]) == 2

    p2 = client.get("/api/inspections?page=2&page_size=2")
    assert p2.status_code == 200
    assert len(p2.json()["items"]) == 1

    filtered = client.get("/api/inspections?mandi_name=Nashik")
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1

    assert client.get("/api/inspections/99999").status_code == 404
    assert client.get("/api/inspections/99999/report").status_code == 404
    assert (
        client.post(
            "/api/inspections/99999/override",
            json={
                "bulb_record_id": 1,
                "new_condition_class": "Healthy",
                "actor": "Inspector",
                "reason": "Testing 404",
            },
        ).status_code
        == 404
    )


def test_human_review_override_and_audit_logging(api_client) -> None:
    """Overriding a bulb updates its grade, recalculates lot verdict, and logs AuditLog."""
    client, app, _ = api_client
    app.dependency_overrides[get_vision_pipeline] = lambda: MockVisionPipeline()

    created = client.post(
        "/api/inspect/upload",
        data={
            "lot_number": "LOT-OVR-1",
            "mandi_name": "Lasalgaon",
            "inspector_name": "Rithvik",
        },
        files={"file": ("lot.jpg", make_test_image_bytes("JPEG"), "image/jpeg")},
    ).json()

    flagged_bulb = created["bulbs"][1]
    assert flagged_bulb["condition_class"] == "Rotten"
    assert flagged_bulb["grade"] == "URS"
    assert created["lot_verdict"] == "REJECTED"

    # Invalid bulb_record_id returns 404.
    bad_bulb = client.post(
        f"/api/inspections/{created['id']}/override",
        json={
            "bulb_record_id": 99999,
            "new_condition_class": "Healthy",
            "actor": "Supervisor",
            "reason": "Non-existent bulb",
        },
    )
    assert bad_bulb.status_code == 404

    override_resp = client.post(
        f"/api/inspections/{created['id']}/override",
        json={
            "bulb_record_id": flagged_bulb["id"],
            "new_condition_class": "Healthy",
            "actor": "Supervisor-01",
            "reason": "Surface shadow misclassified as rot",
        },
    )
    assert override_resp.status_code == 200
    body = override_resp.json()

    assert body["audit_log"]["old_value"] == "Rotten"
    assert body["audit_log"]["new_value"] == "Healthy"
    assert body["audit_log"]["reason"] == "Surface shadow misclassified as rot"
    assert body["audit_log"]["actor"] == "Supervisor-01"

    updated_inspection = body["inspection"]
    assert updated_inspection["grade_a_count"] == 2
    assert updated_inspection["urs_count"] == 0
    assert updated_inspection["lot_verdict"] == "ACCEPTED"
    assert updated_inspection["bulbs"][1]["inspector_override"] == "Healthy"
    assert updated_inspection["bulbs"][1]["grade"] == "Grade A"
    assert updated_inspection["bulbs"][1]["is_flagged_for_review"] is False
    assert len(updated_inspection["audit_logs"]) == 1


def test_rules_get_and_update(api_client) -> None:
    """GET /api/rules returns defaults and PUT /api/rules persists versioned rules."""
    client, _, _ = api_client

    initial = client.get("/api/rules")
    assert initial.status_code == 200
    assert initial.json()["version"] == "v1.2.0-2026"
    assert initial.json()["source"] == "documented_defaults"

    new_payload = {
        "rule_version": "v1.3.0-2026",
        "standard_authority": "ICAR-DOGR / Ministry of Consumer Affairs",
        "size_thresholds_mm": {
            "grade_a_min_diameter": 50.0,
            "grade_b_min_diameter": 38.0,
            "undersized_max_diameter": 38.0,
        },
        "tolerances": {
            "max_allowed_urs_pct_for_acceptance": 8.0,
            "max_allowed_urs_pct_for_conditional": 15.0,
        },
        "defect_severity_mapping": {
            "Healthy": "PASS",
            "Damaged": "REJECT",
            "Rotten": "REJECT",
            "Sprouted": "REJECT",
        },
    }
    updated = client.put("/api/rules", json=new_payload)
    assert updated.status_code == 200
    assert updated.json()["version"] == "v1.3.0-2026"
    assert updated.json()["source"] == "database"

    after = client.get("/api/rules")
    assert after.status_code == 200
    assert after.json()["version"] == "v1.3.0-2026"
    assert after.json()["rules"]["size_thresholds_mm"]["grade_a_min_diameter"] == 50.0

    # Reusing the same rule_version returns 409 Conflict to preserve audit traceability.
    duplicate = client.put("/api/rules", json=new_payload)
    assert duplicate.status_code == 409


def test_pdf_report_unavailable_and_mocked_generation(api_client) -> None:
    """PDF endpoint returns 503 when module is missing and streams/caches PDF when mocked."""
    client, app, _ = api_client
    app.dependency_overrides[get_vision_pipeline] = lambda: MockVisionPipeline()

    created = client.post(
        "/api/inspect/upload",
        data={"lot_number": "LOT-PDF-1", "mandi_name": "Nashik", "inspector_name": "Rithvik"},
        files={"file": ("lot.jpg", make_test_image_bytes("JPEG"), "image/jpeg")},
    ).json()
    inspection_id = created["id"]

    # Without report generator module -> 503.
    missing_pdf = client.get(f"/api/inspections/{inspection_id}/report")
    assert missing_pdf.status_code == 503
    assert missing_pdf.json()["error"] == "pipeline_unavailable"
    assert "src.reports.pdf_generator" in missing_pdf.json()["missing_modules"]

    # With mocked report generator -> 200 PDF + stored asset cached on subsequent calls.
    mock_pdf_gen = MockReportGenerator()
    app.dependency_overrides[get_report_generator] = lambda: mock_pdf_gen

    pdf_resp1 = client.get(f"/api/inspections/{inspection_id}/report")
    assert pdf_resp1.status_code == 200
    assert pdf_resp1.headers["content-type"] == "application/pdf"
    assert pdf_resp1.content.startswith(b"%PDF-1.4")
    assert mock_pdf_gen.call_count == 1

    # Second call serves the verified stored PDF without regenerating.
    pdf_resp2 = client.get(f"/api/inspections/{inspection_id}/report")
    assert pdf_resp2.status_code == 200
    assert pdf_resp2.content == pdf_resp1.content
    assert mock_pdf_gen.call_count == 1
