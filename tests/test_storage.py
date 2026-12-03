"""Unit tests for disk media storage, path safety, and SHA-256 integrity."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.storage.image_store import (
    ImageStore,
    InvalidAssetTypeError,
    InvalidFileExtensionError,
    PathTraversalError,
    StorageError,
)


@pytest.fixture()
def temp_store(tmp_path: Path) -> ImageStore:
    """Create an isolated ImageStore rooted inside pytest's temporary directory."""
    return ImageStore(storage_root=tmp_path / "storage")


def test_storage_subdirectories_created(temp_store: ImageStore) -> None:
    """All four documented storage folders are initialized automatically."""
    root = temp_store.storage_root
    assert (root / "images" / "uploads").is_dir()
    assert (root / "images" / "annotated").is_dir()
    assert (root / "images" / "crops").is_dir()
    assert (root / "reports").is_dir()


def test_save_files_and_sha256_checksum_correctness(temp_store: ImageStore) -> None:
    """Saved files have unique names, expected URLs, and exact SHA-256 digests."""
    payload = b"\xff\xd8\xff\xe0synthetic-onion-image-bytes"
    expected_hash = hashlib.sha256(payload).hexdigest()

    asset1 = temp_store.save_bytes(payload, "sample.jpg", asset_type="original", prefix="lot_42")
    asset2 = temp_store.save_bytes(payload, "sample.jpg", asset_type="original", prefix="lot_42")

    assert asset1.filename != asset2.filename
    assert asset1.filename.startswith("lot_42_")
    assert asset1.file_size_bytes == len(payload)
    assert asset1.sha256_hash == expected_hash
    assert asset1.public_url == f"/media/{asset1.relative_path}"
    assert Path(asset1.file_path).is_file()
    assert temp_store.verify_integrity(asset1.file_path, expected_hash) is True
    assert temp_store.verify_integrity(asset1.relative_path, expected_hash) is True

    # Also verify PDF report storage works in reports/.
    pdf_bytes = b"%PDF-1.4\n%test-pdf-content\n%%EOF"
    pdf_hash = hashlib.sha256(pdf_bytes).hexdigest()
    pdf_asset = temp_store.save_bytes(pdf_bytes, "inspection_report.pdf", asset_type="report_pdf")
    assert pdf_asset.relative_path.startswith("reports/")
    assert temp_store.verify_integrity(pdf_asset.file_path, pdf_hash) is True


def test_detect_modified_and_missing_files(temp_store: ImageStore) -> None:
    """Tampering with or deleting a stored file fails integrity verification."""
    original_bytes = b"authentic-annotated-overlay-data"
    asset = temp_store.save_bytes(original_bytes, "overlay.png", asset_type="annotated")
    assert temp_store.verify_integrity(asset.file_path, asset.sha256_hash) is True

    # Simulate post-inspection tampering by overwriting 1 byte.
    stored_path = Path(asset.file_path)
    stored_path.write_bytes(b"tampered-annotated-overlay-data")
    assert temp_store.verify_integrity(asset.file_path, asset.sha256_hash) is False

    # Missing file returns False instead of crashing.
    stored_path.unlink()
    assert temp_store.verify_integrity(asset.file_path, asset.sha256_hash) is False


@pytest.mark.parametrize(
    ("filename", "asset_type"),
    [
        ("malware.exe", "original"),
        ("script.py", "annotated"),
        ("no_extension", "crop"),
        ("image.jpg", "report_pdf"),  # image extension not allowed for PDF report
        ("report.pdf", "original"),  # PDF extension not allowed for image upload
    ],
)
def test_invalid_file_extensions_rejected(
    temp_store: ImageStore, filename: str, asset_type: str
) -> None:
    """Disallowed or mismatched file extensions raise InvalidFileExtensionError."""
    with pytest.raises(InvalidFileExtensionError):
        temp_store.save_bytes(b"dummy-content", filename, asset_type=asset_type)


@pytest.mark.parametrize(
    "unsafe_filename",
    [
        "../secret.jpg",
        "../../etc/passwd.jpg",
        "subdir/photo.jpg",
        r"subdir\photo.jpg",
        "bad\x00name.jpg",
    ],
)
def test_path_traversal_on_save_rejected(temp_store: ImageStore, unsafe_filename: str) -> None:
    """Filenames containing directory separators, '..' or null bytes are rejected."""
    with pytest.raises(PathTraversalError):
        temp_store.save_bytes(b"dummy-image-bytes", unsafe_filename, asset_type="original")


def test_path_traversal_on_verify_rejected(temp_store: ImageStore, tmp_path: Path) -> None:
    """Verifying a path outside storage_root raises PathTraversalError."""
    outside_file = tmp_path / "outside.jpg"
    outside_file.write_bytes(b"outside-content")
    outside_hash = hashlib.sha256(b"outside-content").hexdigest()

    with pytest.raises(PathTraversalError):
        temp_store.verify_integrity("../outside.jpg", outside_hash)

    with pytest.raises(PathTraversalError):
        temp_store.verify_integrity(outside_file, outside_hash)


def test_invalid_asset_type_and_empty_payload(temp_store: ImageStore) -> None:
    """Unknown asset types and empty payloads raise clear StorageError subclasses."""
    with pytest.raises(InvalidAssetTypeError):
        temp_store.save_bytes(b"data", "bulb.jpg", asset_type="unknown_type")

    with pytest.raises(StorageError):
        temp_store.save_bytes(b"", "empty.jpg", asset_type="original")
