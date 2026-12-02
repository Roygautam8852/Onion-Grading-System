"""REST endpoints for onion lot inspection, history, overrides, and PDF reports."""

from __future__ import annotations

import base64
import binascii
import re
import warnings
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from src.api.dependencies import (
    LOW_CONFIDENCE_THRESHOLD,
    GradingEngineProtocol,
    PipelineUnavailableError,
    ReportGeneratorProtocol,
    VisionPipelineProtocol,
    detect_teammate_modules,
    get_db_session,
    get_grading_engine,
    get_image_store,
    get_report_generator,
    get_vision_pipeline,
    resolve_active_rules,
)
from src.api.schemas import (
    AuditLogResponse,
    InspectionDetailResponse,
    InspectionSummaryResponse,
    OverrideRequest,
    OverrideResponse,
    PaginatedInspectionsResponse,
    WebcamInspectionRequest,
)
from src.database.db_service import (
    DatabaseServiceError,
    create_inspection,
    get_inspection_by_id,
    list_inspections,
    record_audit_log,
    save_bulb_records,
    save_image_asset,
    update_inspection_summary,
)
from src.database.models import Inspection
from src.storage.image_store import ALLOWED_EXTENSIONS, ImageStore

router = APIRouter(prefix="/api", tags=["Inspections"])

_DATA_URI_PATTERN = re.compile(r"^data:image/(?P<subtype>[A-Za-z0-9.+-]+);base64,(?P<data>.+)$", re.DOTALL)
_MIME_SUBTYPE_TO_EXT = {
    "jpeg": ".jpg",
    "jpg": ".jpg",
    "png": ".png",
    "webp": ".webp",
}
_EXTENSION_TO_PIL_FORMAT = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
}
MAX_IMAGE_WIDTH = 10_000
MAX_IMAGE_HEIGHT = 10_000
MAX_IMAGE_PIXELS = 40_000_000


def _to_detail_response(
    inspection: Inspection,
    *,
    pipeline_mode: str = "stored",
) -> InspectionDetailResponse:
    """Convert an ORM ``Inspection`` (with eager-loaded relations) to its API schema."""
    base = InspectionSummaryResponse.model_validate(inspection)
    return InspectionDetailResponse(
        **base.model_dump(),
        bulbs=list(inspection.bulbs),
        image_assets=list(inspection.image_assets),
        audit_logs=list(inspection.audit_logs),
        pipeline_mode=pipeline_mode,
    )


def _verify_and_decode_image(*, image_bytes: bytes, extension: str) -> None:
    """Validate format, safe dimensions, structural integrity, and full pixel decode."""
    expected_format = _EXTENSION_TO_PIL_FORMAT.get(extension.lower())
    if expected_format is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported image extension '{extension}'.",
        )

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(image_bytes)) as img:
                detected_format = (img.format or "").upper()
                if detected_format not in {"JPEG", "PNG", "WEBP"}:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail=(
                            f"Unsupported or unrecognized image format "
                            f"'{detected_format or 'unknown'}'. Supported formats: JPEG, PNG, WEBP."
                        ),
                    )
                if detected_format != expected_format:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail=(
                            f"Image format '{detected_format}' does not match filename "
                            f"extension '{extension}' (expected '{expected_format}')."
                        ),
                    )

                width, height = img.size
                if width <= 0 or height <= 0:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail="Image dimensions must be positive.",
                    )
                if (
                    width > MAX_IMAGE_WIDTH
                    or height > MAX_IMAGE_HEIGHT
                    or (width * height) > MAX_IMAGE_PIXELS
                ):
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail=(
                            f"Image dimensions {width}x{height} exceed maximum allowed limits "
                            f"({MAX_IMAGE_WIDTH}x{MAX_IMAGE_HEIGHT}, {MAX_IMAGE_PIXELS} pixels)."
                        ),
                    )

                img.verify()

            # Reopen and force pixel decoding to catch truncated or corrupted data streams.
            with Image.open(BytesIO(image_bytes)) as decoded_img:
                decoded_img.load()
    except HTTPException:
        raise
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        SyntaxError,
        EOFError,
        ValueError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid, corrupted, or truncated image file: {exc}",
        ) from exc


def _cleanup_saved_files(file_paths: list[Path]) -> None:
    """Best-effort removal of stored files when a transaction fails mid-request."""
    for path in file_paths:
        path.unlink(missing_ok=True)


def _validate_image_payload(
    *,
    image_bytes: bytes,
    filename: str,
    image_store: ImageStore,
) -> str:
    """Validate filename, extension, non-emptiness, size limit, and full Pillow decode."""
    if not filename or not filename.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded file must have a valid filename.",
        )

    # Validate path safety and extension using ImageStore rules before decoding.
    extension = image_store._validate_filename_and_extension(filename, "original")

    if len(image_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded image file is empty.",
        )
    if len(image_bytes) > image_store.max_file_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Image exceeds max allowed size of {image_store.max_file_size_bytes} bytes.",
        )

    _verify_and_decode_image(image_bytes=image_bytes, extension=extension)
    return filename


def _require_vision_pipeline(
    vision_pipeline: VisionPipelineProtocol | None,
) -> VisionPipelineProtocol:
    """Return an active vision pipeline or raise 503 with missing module details."""
    if vision_pipeline is not None:
        return vision_pipeline

    availability = detect_teammate_modules()
    missing = [
        f"src.{'ai' if name == 'yolo_detector' else 'calibration'}.{name}"
        for name in ("yolo_detector", "calibrator", "size_estimator")
        if not availability.get(name, False)
    ]
    raise PipelineUnavailableError(
        message=(
            "Computer vision and calibration pipeline modules are not implemented yet. "
            "Cannot run onion detection without YOLO and calibration modules."
        ),
        missing_modules=missing,
    )


def _execute_inspection_pipeline(
    *,
    db: Session,
    image_store: ImageStore,
    vision_pipeline: VisionPipelineProtocol | None,
    grading_engine: GradingEngineProtocol,
    image_bytes: bytes,
    filename: str,
    lot_number: str,
    mandi_name: str,
    inspector_name: str,
) -> InspectionDetailResponse:
    """Shared orchestration for both file-upload and webcam inspection endpoints."""
    if not lot_number.strip() or not mandi_name.strip() or not inspector_name.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="lot_number, mandi_name, and inspector_name must be non-empty.",
        )

    validated_name = _validate_image_payload(
        image_bytes=image_bytes,
        filename=filename,
        image_store=image_store,
    )
    active_pipeline = _require_vision_pipeline(vision_pipeline)

    # Run inference/grading before touching storage or database so failures leave zero artifacts.
    vision_result = active_pipeline.run_inspection(
        image_bytes=image_bytes,
        filename=validated_name,
    )

    rules_dict, _, _, _ = resolve_active_rules(db)
    bulb_rows: list[dict[str, Any]] = []
    bulb_grades: list[str] = []
    bulb_diameters: list[float] = []

    for bulb in vision_result.bulbs:
        grade = grading_engine.grade_bulb(
            condition_class=bulb.condition_class,
            diameter_mm=bulb.diameter_mm,
            rules=rules_dict,
        )
        bulb_grades.append(grade)
        bulb_diameters.append(bulb.diameter_mm)
        bulb_rows.append(
            {
                "bulb_index": bulb.bulb_index,
                "condition_class": bulb.condition_class,
                "confidence": bulb.confidence,
                "diameter_mm": bulb.diameter_mm,
                "grade": grade,
                "bbox_json": bulb.bbox_json,
                "mask_polygon_json": bulb.mask_polygon_json,
                "is_flagged_for_review": bulb.confidence < LOW_CONFIDENCE_THRESHOLD,
            }
        )

    lot_eval = grading_engine.evaluate_lot(
        grades=bulb_grades,
        diameters_mm=bulb_diameters,
        rules=rules_dict,
    )

    saved_files: list[Path] = []
    try:
        stored_original = image_store.save_bytes(
            image_bytes,
            validated_name,
            asset_type="original",
            prefix=lot_number,
        )
        saved_files.append(Path(stored_original.file_path))

        inspection = create_inspection(
            db,
            lot_number=lot_number,
            mandi_name=mandi_name,
            inspector_name=inspector_name,
            total_count=lot_eval.total_count,
            grade_a_count=lot_eval.grade_a_count,
            grade_b_count=lot_eval.grade_b_count,
            urs_count=lot_eval.urs_count,
            lot_verdict=lot_eval.lot_verdict,
            average_diameter=lot_eval.average_diameter,
            commit=False,
        )

        save_image_asset(db, inspection.id, asset=stored_original, commit=False)

        if vision_result.annotated_image_bytes:
            annotated_name = (
                vision_result.annotated_filename or f"annotated_{Path(validated_name).stem}.png"
            )
            stored_annotated = image_store.save_bytes(
                vision_result.annotated_image_bytes,
                annotated_name,
                asset_type="annotated",
                prefix=lot_number,
            )
            saved_files.append(Path(stored_annotated.file_path))
            save_image_asset(db, inspection.id, asset=stored_annotated, commit=False)

        for bulb in vision_result.bulbs:
            if bulb.crop_bytes:
                crop_name = bulb.crop_filename or f"bulb_{bulb.bulb_index}.jpg"
                stored_crop = image_store.save_bytes(
                    bulb.crop_bytes,
                    crop_name,
                    asset_type="crop",
                    prefix=f"{lot_number}_b{bulb.bulb_index}",
                )
                saved_files.append(Path(stored_crop.file_path))
                save_image_asset(db, inspection.id, asset=stored_crop, commit=False)

        if bulb_rows:
            save_bulb_records(db, inspection.id, bulb_rows, commit=False)

        db.commit()
    except Exception as exc:
        db.rollback()
        _cleanup_saved_files(saved_files)
        if isinstance(exc, SQLAlchemyError):
            raise DatabaseServiceError(f"Failed to persist inspection pipeline results: {exc}") from exc
        raise

    refreshed = get_inspection_by_id(db, inspection.id)
    pipeline_mode = "mock" if vision_result.is_mock else "live"
    return _to_detail_response(refreshed, pipeline_mode=pipeline_mode)


def _decode_base64_image(raw_payload: str, fallback_filename: str) -> tuple[bytes, str]:
    """Decode a raw or data-URI base64 image string and resolve a safe filename."""
    payload = raw_payload.strip()
    filename = fallback_filename.strip() or "webcam_capture.jpg"

    match = _DATA_URI_PATTERN.match(payload)
    if match:
        subtype = match.group("subtype").lower()
        payload = match.group("data")
        ext = _MIME_SUBTYPE_TO_EXT.get(subtype)
        if ext is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported base64 image MIME subtype: '{subtype}'.",
            )
        if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS["original"]:
            filename = f"{Path(filename).stem or 'webcam_capture'}{ext}"

    try:
        decoded = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid base64 image payload.",
        ) from exc

    return decoded, filename


@router.post(
    "/inspect/upload",
    response_model=InspectionDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload an onion lot image for AI inspection and grading",
)
async def inspect_upload(
    file: UploadFile = File(...),
    lot_number: str = Form(...),
    mandi_name: str = Form(...),
    inspector_name: str = Form(...),
    db: Session = Depends(get_db_session),
    image_store: ImageStore = Depends(get_image_store),
    vision_pipeline: VisionPipelineProtocol | None = Depends(get_vision_pipeline),
    grading_dep: tuple[GradingEngineProtocol, str] = Depends(get_grading_engine),
) -> InspectionDetailResponse:
    """Validate an uploaded image, run the available pipeline, and persist results."""
    image_bytes = await file.read()
    grading_engine, _ = grading_dep
    return _execute_inspection_pipeline(
        db=db,
        image_store=image_store,
        vision_pipeline=vision_pipeline,
        grading_engine=grading_engine,
        image_bytes=image_bytes,
        filename=file.filename or "",
        lot_number=lot_number,
        mandi_name=mandi_name,
        inspector_name=inspector_name,
    )


@router.post(
    "/inspect/webcam",
    response_model=InspectionDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a WebRTC webcam snapshot (multipart file or base64 JSON)",
)
async def inspect_webcam(
    request: Request,
    db: Session = Depends(get_db_session),
    image_store: ImageStore = Depends(get_image_store),
    vision_pipeline: VisionPipelineProtocol | None = Depends(get_vision_pipeline),
    grading_dep: tuple[GradingEngineProtocol, str] = Depends(get_grading_engine),
) -> InspectionDetailResponse:
    """Accept either multipart webcam snapshots or base64 JSON payloads."""
    content_type = request.headers.get("content-type", "").lower()
    grading_engine, _ = grading_dep

    if "multipart/form-data" in content_type:
        form = await request.form()
        lot_number = str(form.get("lot_number") or "")
        mandi_name = str(form.get("mandi_name") or "")
        inspector_name = str(form.get("inspector_name") or "")
        upload = form.get("file")

        if isinstance(upload, UploadFile) or hasattr(upload, "read"):
            image_bytes = await upload.read()  # type: ignore[union-attr]
            filename = getattr(upload, "filename", None) or "webcam_capture.jpg"
        elif form.get("image_base64"):
            image_bytes, filename = _decode_base64_image(
                str(form.get("image_base64")),
                str(form.get("filename") or "webcam_capture.jpg"),
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Multipart webcam request must include either 'file' or 'image_base64'.",
            )
    else:
        try:
            body = await request.json()
            parsed = WebcamInspectionRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=exc.errors()) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Expected JSON body or multipart/form-data for webcam inspection.",
            ) from exc

        lot_number = parsed.lot_number
        mandi_name = parsed.mandi_name
        inspector_name = parsed.inspector_name
        image_bytes, filename = _decode_base64_image(parsed.image_base64, parsed.filename)

    return _execute_inspection_pipeline(
        db=db,
        image_store=image_store,
        vision_pipeline=vision_pipeline,
        grading_engine=grading_engine,
        image_bytes=image_bytes,
        filename=filename,
        lot_number=lot_number,
        mandi_name=mandi_name,
        inspector_name=inspector_name,
    )


@router.get(
    "/inspections",
    response_model=PaginatedInspectionsResponse,
    status_code=status.HTTP_200_OK,
    summary="List paginated inspection history",
)
def get_inspections(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    lot_number: str | None = Query(default=None),
    mandi_name: str | None = Query(default=None),
    lot_verdict: str | None = Query(default=None),
    db: Session = Depends(get_db_session),
) -> PaginatedInspectionsResponse:
    """Return newest-first paginated inspection records from the database."""
    result = list_inspections(
        db,
        page=page,
        page_size=page_size,
        lot_number=lot_number,
        mandi_name=mandi_name,
        lot_verdict=lot_verdict,
    )
    return PaginatedInspectionsResponse(
        items=[InspectionSummaryResponse.model_validate(item) for item in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        total_pages=result.total_pages,
    )


@router.get(
    "/inspections/{inspection_id}",
    response_model=InspectionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve full details for a single inspection",
)
def get_inspection(
    inspection_id: int,
    db: Session = Depends(get_db_session),
) -> InspectionDetailResponse:
    """Return full inspection metadata, bulbs, image assets, and audit logs."""
    inspection = get_inspection_by_id(db, inspection_id)
    return _to_detail_response(inspection)


@router.post(
    "/inspections/{inspection_id}/override",
    response_model=OverrideResponse,
    status_code=status.HTTP_200_OK,
    summary="Apply a human-in-the-loop override and recalculate lot grading",
)
def override_bulb_classification(
    inspection_id: int,
    payload: OverrideRequest,
    db: Session = Depends(get_db_session),
    grading_dep: tuple[GradingEngineProtocol, str] = Depends(get_grading_engine),
) -> OverrideResponse:
    """Record an inspector override in ``AuditLog`` and recalculate lot summary."""
    if not payload.actor.strip() or not payload.reason.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="actor and reason must be non-empty.",
        )

    inspection = get_inspection_by_id(db, inspection_id)
    target_bulb = next(
        (bulb for bulb in inspection.bulbs if bulb.id == payload.bulb_record_id),
        None,
    )
    if target_bulb is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"BulbRecord id={payload.bulb_record_id} was not found "
                f"for inspection_id={inspection_id}."
            ),
        )

    previous_value = target_bulb.inspector_override or target_bulb.condition_class
    target_bulb.inspector_override = payload.new_condition_class
    target_bulb.override_notes = payload.reason.strip()
    target_bulb.is_flagged_for_review = False

    rules_dict, _, _, _ = resolve_active_rules(db)
    grading_engine, grading_source = grading_dep

    regraded_grades: list[str] = []
    diameters: list[float] = []
    for bulb in inspection.bulbs:
        effective_condition = bulb.inspector_override or bulb.condition_class
        new_grade = grading_engine.grade_bulb(
            condition_class=effective_condition,
            diameter_mm=bulb.diameter_mm,
            rules=rules_dict,
        )
        bulb.grade = new_grade
        regraded_grades.append(new_grade)
        diameters.append(bulb.diameter_mm)

    lot_eval = grading_engine.evaluate_lot(
        grades=regraded_grades,
        diameters_mm=diameters,
        rules=rules_dict,
    )

    try:
        audit_entry = record_audit_log(
            db,
            inspection_id=inspection.id,
            bulb_record_id=target_bulb.id,
            actor=payload.actor.strip(),
            old_value=previous_value,
            new_value=payload.new_condition_class,
            reason=payload.reason.strip(),
            commit=False,
        )

        update_inspection_summary(
            db,
            inspection.id,
            total_count=lot_eval.total_count,
            grade_a_count=lot_eval.grade_a_count,
            grade_b_count=lot_eval.grade_b_count,
            urs_count=lot_eval.urs_count,
            lot_verdict=lot_eval.lot_verdict,
            average_diameter=lot_eval.average_diameter,
            commit=False,
        )
        db.commit()
        db.refresh(audit_entry)
    except SQLAlchemyError as exc:
        db.rollback()
        raise DatabaseServiceError(f"Failed to record override and update summary: {exc}") from exc

    refreshed = get_inspection_by_id(db, inspection.id)
    return OverrideResponse(
        inspection=_to_detail_response(refreshed),
        audit_log=AuditLogResponse.model_validate(audit_entry),
        grading_source=grading_source,
    )


@router.get(
    "/inspections/{inspection_id}/report",
    status_code=status.HTTP_200_OK,
    summary="Generate or download the official PDF inspection certificate",
)
def download_inspection_report(
    inspection_id: int,
    regenerate: bool = Query(default=False),
    db: Session = Depends(get_db_session),
    image_store: ImageStore = Depends(get_image_store),
    report_generator: ReportGeneratorProtocol | None = Depends(get_report_generator),
) -> Response:
    """Return an existing verified PDF report or compile one via the PDF module."""
    inspection = get_inspection_by_id(db, inspection_id)
    download_name = f"inspection_{inspection_id}_report.pdf"

    if not regenerate:
        existing_reports = [
            asset for asset in inspection.image_assets if asset.asset_type == "report_pdf"
        ]
        if existing_reports:
            latest_report = existing_reports[-1]
            if image_store.verify_integrity(latest_report.file_path, latest_report.sha256_hash):
                pdf_bytes = Path(latest_report.file_path).read_bytes()
                return Response(
                    content=pdf_bytes,
                    media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{download_name}"'},
                )

    if report_generator is None:
        raise PipelineUnavailableError(
            message=(
                "PDF report generator module (src.reports.pdf_generator) is not implemented yet."
            ),
            missing_modules=["src.reports.pdf_generator"],
        )

    inspection_payload = _to_detail_response(inspection).model_dump(mode="json")
    pdf_bytes = report_generator.generate_inspection_pdf(inspection_data=inspection_payload)
    if not pdf_bytes:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Report generator returned an empty PDF payload.",
        )

    stored_pdf = image_store.save_bytes(
        pdf_bytes,
        download_name,
        asset_type="report_pdf",
        prefix=f"lot_{inspection.lot_number}",
    )
    try:
        save_image_asset(db, inspection.id, asset=stored_pdf)
    except Exception:
        _cleanup_saved_files([Path(stored_pdf.file_path)])
        raise

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{download_name}"'},
    )
