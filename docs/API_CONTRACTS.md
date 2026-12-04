# OnionGrade AI — FastAPI REST API Contracts

This document describes the exact HTTP endpoints, request payloads, response schemas, and error formats currently implemented in the FastAPI backend for React (`frontend/`) integration.

---

## Connection Details

* **Backend Base URL:** `http://localhost:8000`
* **Allowed CORS Origins:** `http://localhost:5173`, `http://127.0.0.1:5173`
* **Interactive Swagger Docs:** `http://localhost:8000/docs`
* **Static Media Prefix:** `http://localhost:8000/media/...` (append `public_url` returned in `image_assets`)

> **Integration Status Note:** Currently, `POST /api/inspect/upload`, `POST /api/inspect/webcam`, and `GET /api/inspections/{inspection_id}/report` return `503 Service Unavailable` until the missing teammate modules (`src/ai/yolo_detector.py`, `src/calibration/calibrator.py`, `src/calibration/size_estimator.py`, `src/reports/pdf_generator.py`) are implemented and wired into `src/api/dependencies.py`.

---

## 1. Health Check

### `GET /health`

Checks database connectivity, local media storage readiness, and availability of teammate modules.

* **Status Codes:** `200 OK`
* **Example Response (`200 OK`):**
```json
{
  "status": "ok",
  "app_name": "OnionGrade AI",
  "version": "0.1.0",
  "database": "connected",
  "storage": "ready",
  "pipeline_modules": {
    "yolo_detector": false,
    "calibrator": false,
    "size_estimator": false,
    "grading_engine": false,
    "pdf_generator": false
  }
}
```

---

## 2. Inspection via File Upload

### `POST /api/inspect/upload`

Accepts a multipart image upload plus lot metadata, runs the vision + calibration + grading pipeline (when available), persists assets and database records, and returns full inspection details.

* **Content-Type:** `multipart/form-data`
* **Required Form Fields:**
  * `file` (file): `.jpg`, `.jpeg`, `.png`, or `.webp` (non-empty, max 20 MB, valid decodable image matching extension, max `10000x10000` / 40 MP)
  * `lot_number` (string, non-empty)
  * `mandi_name` (string, non-empty)
  * `inspector_name` (string, non-empty)
* **Example Request (`curl` / `FormData`):**
```bash
curl -X POST http://localhost:8000/api/inspect/upload \
  -F "lot_number=LOT-2026-101" \
  -F "mandi_name=Lasalgaon APMC" \
  -F "inspector_name=Gautam" \
  -F "file=@sample_lot.jpg"
```
* **Status Codes:** `201 Created`, `400 Bad Request`, `413 Content Too Large`, `422 Unprocessable Content`, `500 Internal Server Error`, `503 Service Unavailable`
* **Example Response (`201 Created`):**
```json
{
  "id": 1,
  "lot_number": "LOT-2026-101",
  "mandi_name": "Lasalgaon APMC",
  "inspector_name": "Gautam",
  "total_count": 2,
  "grade_a_count": 1,
  "grade_b_count": 0,
  "urs_count": 1,
  "lot_verdict": "REJECTED",
  "average_diameter": 49.0,
  "created_at": "2026-12-02T00:00:00Z",
  "pipeline_mode": "live",
  "bulbs": [
    {
      "id": 1,
      "inspection_id": 1,
      "bulb_index": 0,
      "condition_class": "Healthy",
      "confidence": 0.95,
      "diameter_mm": 50.0,
      "grade": "Grade A",
      "bbox_json": [10, 10, 100, 100],
      "mask_polygon_json": [[10, 10], [100, 10], [100, 100]],
      "is_flagged_for_review": false,
      "inspector_override": null,
      "override_notes": null
    },
    {
      "id": 2,
      "inspection_id": 1,
      "bulb_index": 1,
      "condition_class": "Rotten",
      "confidence": 0.61,
      "diameter_mm": 48.0,
      "grade": "URS",
      "bbox_json": [120, 15, 210, 105],
      "mask_polygon_json": [[120, 15], [210, 15], [210, 105]],
      "is_flagged_for_review": true,
      "inspector_override": null,
      "override_notes": null
    }
  ],
  "image_assets": [
    {
      "id": 1,
      "inspection_id": 1,
      "asset_type": "original",
      "file_path": "/abs/path/data/storage/images/uploads/LOT-2026-101_20261202T000000Z_ab12cd34ef56.jpg",
      "public_url": "/media/images/uploads/LOT-2026-101_20261202T000000Z_ab12cd34ef56.jpg",
      "file_size_bytes": 124560,
      "sha256_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
      "created_at": "2026-12-02T00:00:00Z"
    }
  ],
  "audit_logs": []
}
```
* **Error Responses:**
  * `400 Bad Request` (invalid extension or unsafe path):
    ```json
    {"error": "storage_validation_error", "detail": "File extension '.txt' is not allowed for 'original'. Allowed: .jpeg, .jpg, .png, .webp"}
    ```
  * `422 Unprocessable Content` (empty file, corrupted/truncated image, format mismatch, or excessive dimensions):
    ```json
    {"detail": "Image format 'PNG' does not match filename extension '.jpg' (expected 'JPEG')."}
    ```
  * `413 Content Too Large` (file exceeds configured max upload size).
  * `503 Service Unavailable` (vision/calibration modules not yet installed):
    ```json
    {
      "error": "pipeline_unavailable",
      "detail": "Computer vision and calibration pipeline modules are not implemented yet. Cannot run onion detection without YOLO and calibration modules.",
      "missing_modules": ["src.ai.yolo_detector", "src.calibration.calibrator", "src.calibration.size_estimator"]
    }
    ```

---

## 3. Inspection via Live WebRTC Webcam

### `POST /api/inspect/webcam`

Accepts either a `multipart/form-data` snapshot (`file` or `image_base64`) OR an `application/json` base64 payload.

* **Option A — JSON Request (`application/json`):**
  * Required fields: `lot_number` (1–100 chars), `mandi_name` (1–150 chars), `inspector_name` (1–120 chars), `image_base64` (raw base64 or `data:image/<type>;base64,...`)
  * Optional field: `filename` (default `"webcam_capture.jpg"`)
```json
{
  "lot_number": "LOT-WC-102",
  "mandi_name": "Pimpalgaon",
  "inspector_name": "Gautam",
  "image_base64": "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQ...",
  "filename": "webcam_capture.jpg"
}
```
* **Option B — Multipart Request (`multipart/form-data`):**
  * Form fields: `lot_number`, `mandi_name`, `inspector_name`, and either `file` (`UploadFile`) or `image_base64` (+ optional `filename`).
* **Status Codes:** `201 Created`, `400 Bad Request`, `413 Content Too Large`, `422 Unprocessable Content`, `500 Internal Server Error`, `503 Service Unavailable`
* **Response (`201 Created`):** Same `InspectionDetailResponse` structure as `POST /api/inspect/upload`.

---

## 4. Paginated Inspection History

### `GET /api/inspections`

Returns newest-first paginated inspection summaries for the dashboard history table.

* **Query Parameters (all optional):**
  * `page` (int, default `1`, min `1`)
  * `page_size` (int, default `20`, min `1`, max `200`)
  * `lot_number` (string, partial case-insensitive match)
  * `mandi_name` (string, partial case-insensitive match)
  * `lot_verdict` (string, exact match e.g. `ACCEPTED`, `CONDITIONAL_ACCEPTANCE`, `REJECTED`, `PENDING`)
* **Status Codes:** `200 OK`, `422 Unprocessable Content`
* **Example Response (`200 OK`):**
```json
{
  "items": [
    {
      "id": 1,
      "lot_number": "LOT-2026-101",
      "mandi_name": "Lasalgaon APMC",
      "inspector_name": "Gautam",
      "total_count": 2,
      "grade_a_count": 1,
      "grade_b_count": 0,
      "urs_count": 1,
      "lot_verdict": "REJECTED",
      "average_diameter": 49.0,
      "created_at": "2026-12-02T00:00:00Z"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20,
  "total_pages": 1
}
```

---

## 5. Single Inspection Detail

### `GET /api/inspections/{inspection_id}`

Retrieves full lot metadata, per-bulb detections, media asset URLs + SHA-256 hashes, and audit logs.

* **Path Parameter:** `inspection_id` (int)
* **Status Codes:** `200 OK`, `404 Not Found`
* **Response (`200 OK`):** `InspectionDetailResponse` (same structure as `POST /api/inspect/upload`, with `pipeline_mode: "stored"`).
* **Error Response (`404 Not Found`):**
```json
{
  "error": "not_found",
  "detail": "Inspection with id=99999 was not found."
}
```

---

## 6. Human-in-the-Loop Override

### `POST /api/inspections/{inspection_id}/override`

Records an inspector's manual condition override in `audit_logs`, preserves the previous class and reason, clears `is_flagged_for_review`, re-grades the bulbs, and recalculates lot counts and `lot_verdict`.

* **Path Parameter:** `inspection_id` (int)
* **Content-Type:** `application/json`
* **Required Body Fields:**
  * `bulb_record_id` (int, `>= 1`)
  * `new_condition_class` (one of `"Healthy"`, `"Damaged"`, `"Rotten"`, `"Sprouted"`)
  * `actor` (string, 1–120 chars, non-empty)
  * `reason` (string, 1–1000 chars, non-empty)
* **Example Request:**
```json
{
  "bulb_record_id": 2,
  "new_condition_class": "Healthy",
  "actor": "Inspector-01",
  "reason": "Surface shadow misclassified as rot"
}
```
* **Status Codes:** `200 OK`, `404 Not Found`, `422 Unprocessable Content`, `500 Internal Server Error`
* **Example Response (`200 OK`):**
```json
{
  "inspection": {
    "id": 1,
    "lot_number": "LOT-2026-101",
    "mandi_name": "Lasalgaon APMC",
    "inspector_name": "Gautam",
    "total_count": 2,
    "grade_a_count": 2,
    "grade_b_count": 0,
    "urs_count": 0,
    "lot_verdict": "ACCEPTED",
    "average_diameter": 49.0,
    "created_at": "2026-12-02T00:00:00Z",
    "pipeline_mode": "stored",
    "bulbs": [],
    "image_assets": [],
    "audit_logs": []
  },
  "audit_log": {
    "id": 1,
    "inspection_id": 1,
    "bulb_record_id": 2,
    "actor": "Inspector-01",
    "old_value": "Rotten",
    "new_value": "Healthy",
    "reason": "Surface shadow misclassified as rot",
    "created_at": "2026-12-02T00:05:00Z"
  },
  "grading_source": "documented_rules_evaluator"
}
```
* **Error Responses:**
  * `404 Not Found` (unknown `inspection_id` or `bulb_record_id` does not belong to `inspection_id`):
    ```json
    {"detail": "BulbRecord id=99999 was not found for inspection_id=1."}
    ```
  * `422 Unprocessable Content` (invalid `new_condition_class` or blank `actor`/`reason`).

---

## 7. PDF Quality Certificate Download

### `GET /api/inspections/{inspection_id}/report`

Returns an integrity-verified cached PDF certificate if already stored, or generates and stores a new PDF via Chethan's PDF generator module when available.

* **Path Parameter:** `inspection_id` (int)
* **Query Parameter:** `regenerate` (bool, default `false`)
* **Status Codes:** `200 OK`, `404 Not Found`, `500 Internal Server Error`, `503 Service Unavailable`
* **Success Response (`200 OK`):**
  * `Content-Type: application/pdf`
  * `Content-Disposition: attachment; filename="inspection_{inspection_id}_report.pdf"`
  * Binary PDF stream
* **Error Response (`503 Service Unavailable`):**
```json
{
  "error": "pipeline_unavailable",
  "detail": "PDF report generator module (src.reports.pdf_generator) is not implemented yet.",
  "missing_modules": ["src.reports.pdf_generator"]
}
```

---

## 8. Grading Rules Configuration

### `GET /api/rules`

Returns the active grading thresholds and lot tolerances.

* **Status Codes:** `200 OK`
* **Example Response (`200 OK`):**
```json
{
  "version": "v1.2.0-2026",
  "is_active": true,
  "source": "documented_defaults",
  "updated_at": null,
  "rules": {
    "rule_version": "v1.2.0-2026",
    "standard_authority": "ICAR-DOGR / Ministry of Consumer Affairs",
    "size_thresholds_mm": {
      "grade_a_min_diameter": 45.0,
      "grade_b_min_diameter": 35.0,
      "undersized_max_diameter": 35.0
    },
    "tolerances": {
      "max_allowed_urs_pct_for_acceptance": 10.0,
      "max_allowed_urs_pct_for_conditional": 20.0
    },
    "defect_severity_mapping": {
      "Healthy": "PASS",
      "Damaged": "REJECT",
      "Rotten": "REJECT",
      "Sprouted": "REJECT"
    }
  }
}
```

### `PUT /api/rules`

Creates and activates a new versioned `GradingConfig` row in the database without restarting the server.

* **Content-Type:** `application/json`
* **Required Body (`GradingRulesPayload`):**
```json
{
  "rule_version": "v1.3.0-2026",
  "standard_authority": "ICAR-DOGR / Ministry of Consumer Affairs",
  "size_thresholds_mm": {
    "grade_a_min_diameter": 48.0,
    "grade_b_min_diameter": 36.0,
    "undersized_max_diameter": 36.0
  },
  "tolerances": {
    "max_allowed_urs_pct_for_acceptance": 10.0,
    "max_allowed_urs_pct_for_conditional": 20.0
  },
  "defect_severity_mapping": {
    "Healthy": "PASS",
    "Damaged": "REJECT",
    "Rotten": "REJECT",
    "Sprouted": "REJECT"
  }
}
```
* **Status Codes:** `200 OK`, `409 Conflict`, `422 Unprocessable Content`
* **Error Responses:**
  * `409 Conflict` (duplicate `rule_version`):
    ```json
    {
      "detail": "Grading rule version 'v1.3.0-2026' already exists. Provide a new rule_version string to preserve historical traceability."
    }
    ```
  * `422 Unprocessable Content` (e.g., `grade_a_min_diameter < grade_b_min_diameter` or `max_allowed_urs_pct_for_conditional < max_allowed_urs_pct_for_acceptance`).
