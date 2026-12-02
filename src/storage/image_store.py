"""Auditable disk media storage with streaming SHA-256 verification.

Images and PDF reports are stored on disk under ``data/storage/`` (never as
database BLOBs), while only metadata, public URLs, and SHA-256 checksums are
persisted in SQL.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from src.config import get_settings

# Mapping of logical asset types to subdirectories under the storage root.
ASSET_SUBDIRS: dict[str, Path] = {
    "original": Path("images") / "uploads",
    "annotated": Path("images") / "annotated",
    "crop": Path("images") / "crops",
    "report_pdf": Path("reports"),
}

# Allowed file extensions (lowercase, including leading dot) per asset type.
ALLOWED_EXTENSIONS: dict[str, frozenset[str]] = {
    "original": frozenset({".jpg", ".jpeg", ".png", ".webp"}),
    "annotated": frozenset({".jpg", ".jpeg", ".png", ".webp"}),
    "crop": frozenset({".jpg", ".jpeg", ".png", ".webp"}),
    "report_pdf": frozenset({".pdf"}),
}

_CHUNK_SIZE = 64 * 1024  # 64 KiB streaming buffer
_SAFE_PREFIX_PATTERN = re.compile(r"[^A-Za-z0-9_-]+")
_SHA256_HEX_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")


class StorageError(Exception):
    """Base exception for media storage errors."""


class InvalidAssetTypeError(StorageError, ValueError):
    """Raised when an unsupported asset type is requested."""


class InvalidFileExtensionError(StorageError, ValueError):
    """Raised when a file extension is missing or not allowed."""


class PathTraversalError(StorageError, ValueError):
    """Raised when a filename or path attempts to escape the storage root."""


@dataclass(frozen=True, slots=True)
class StoredAsset:
    """Metadata returned after safely storing a media file on disk."""

    asset_type: str
    filename: str
    file_path: str
    relative_path: str
    public_url: str
    file_size_bytes: int
    sha256_hash: str


class ImageStore:
    """Manages local media files with path-traversal protection and SHA-256 hashing."""

    def __init__(
        self,
        storage_root: str | Path | None = None,
        media_url_prefix: str | None = None,
        max_file_size_bytes: int | None = None,
    ) -> None:
        settings = get_settings()
        root = Path(storage_root) if storage_root is not None else settings.storage_dir
        self.storage_root: Path = root.resolve()
        prefix = media_url_prefix if media_url_prefix is not None else settings.media_url_prefix
        self.media_url_prefix: str = "/" + prefix.strip("/")
        self.max_file_size_bytes: int = (
            max_file_size_bytes
            if max_file_size_bytes is not None
            else settings.max_upload_size_bytes
        )
        self.ensure_directories()

    def ensure_directories(self) -> None:
        """Create all managed storage subdirectories if they do not exist."""
        self.storage_root.mkdir(parents=True, exist_ok=True)
        for rel_subdir in ASSET_SUBDIRS.values():
            (self.storage_root / rel_subdir).mkdir(parents=True, exist_ok=True)

    def save_bytes(
        self,
        data: bytes,
        original_filename: str,
        asset_type: str = "original",
        prefix: str | None = None,
    ) -> StoredAsset:
        """Save raw bytes to the appropriate storage folder and compute SHA-256."""
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError("data must be bytes or bytearray")
        if len(data) == 0:
            raise StorageError("Cannot store an empty file.")
        return self.save_stream(
            stream=BytesIO(data),
            original_filename=original_filename,
            asset_type=asset_type,
            prefix=prefix,
        )

    def save_stream(
        self,
        stream: BinaryIO,
        original_filename: str,
        asset_type: str = "original",
        prefix: str | None = None,
    ) -> StoredAsset:
        """Stream binary data to disk while calculating SHA-256 in a single pass."""
        if asset_type not in ASSET_SUBDIRS:
            raise InvalidAssetTypeError(
                f"Unsupported asset_type '{asset_type}'. "
                f"Expected one of: {', '.join(sorted(ASSET_SUBDIRS))}"
            )

        extension = self._validate_filename_and_extension(original_filename, asset_type)
        unique_name = self._build_unique_filename(extension=extension, prefix=prefix)
        target_dir = (self.storage_root / ASSET_SUBDIRS[asset_type]).resolve()
        target_path = self._resolve_within_root(target_dir / unique_name)

        hasher = hashlib.sha256()
        total_bytes = 0
        temp_path = target_path.with_suffix(f"{target_path.suffix}.tmp")

        try:
            with temp_path.open("wb") as out_file:
                while True:
                    chunk = stream.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > self.max_file_size_bytes:
                        raise StorageError(
                            f"File exceeds maximum allowed size of "
                            f"{self.max_file_size_bytes} bytes."
                        )
                    hasher.update(chunk)
                    out_file.write(chunk)

            if total_bytes == 0:
                raise StorageError("Cannot store an empty file.")

            temp_path.replace(target_path)
        except Exception:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
            raise

        relative_posix = target_path.relative_to(self.storage_root).as_posix()
        public_url = f"{self.media_url_prefix}/{relative_posix}"

        return StoredAsset(
            asset_type=asset_type,
            filename=target_path.name,
            file_path=str(target_path),
            relative_path=relative_posix,
            public_url=public_url,
            file_size_bytes=total_bytes,
            sha256_hash=hasher.hexdigest(),
        )

    def compute_sha256(self, file_path: str | Path) -> str:
        """Compute the SHA-256 hex digest of an existing stored file."""
        resolved = self.resolve_stored_path(file_path)
        if not resolved.is_file():
            raise FileNotFoundError(f"Stored file does not exist: {file_path}")

        hasher = hashlib.sha256()
        with resolved.open("rb") as f:
            while True:
                chunk = f.read(_CHUNK_SIZE)
                if not chunk:
                    break
                hasher.update(chunk)
        return hasher.hexdigest()

    def verify_integrity(self, file_path: str | Path, expected_sha256: str) -> bool:
        """Return True if the stored file exists and matches ``expected_sha256``."""
        if not expected_sha256 or not _SHA256_HEX_PATTERN.match(expected_sha256):
            raise ValueError("expected_sha256 must be a valid 64-character hex SHA-256 digest.")

        resolved = self.resolve_stored_path(file_path)
        if not resolved.is_file():
            return False

        actual_hash = self.compute_sha256(resolved)
        return hmac.compare_digest(actual_hash.lower(), expected_sha256.lower())

    def resolve_stored_path(self, file_path: str | Path) -> Path:
        """Resolve a relative or absolute path and guarantee it stays inside ``storage_root``."""
        raw_str = str(file_path)
        if "\x00" in raw_str:
            raise PathTraversalError("Null byte detected in file path.")

        candidate = Path(raw_str)
        if not candidate.is_absolute():
            candidate = self.storage_root / candidate

        return self._resolve_within_root(candidate)

    def _resolve_within_root(self, candidate: Path) -> Path:
        resolved = candidate.resolve()
        if not resolved.is_relative_to(self.storage_root):
            raise PathTraversalError(
                f"Unsafe path '{candidate}' escapes storage root '{self.storage_root}'."
            )
        return resolved

    @staticmethod
    def _validate_filename_and_extension(filename: str, asset_type: str) -> str:
        if not filename or not filename.strip():
            raise InvalidFileExtensionError("Filename cannot be empty.")
        if "\x00" in filename:
            raise PathTraversalError("Null byte detected in filename.")
        if "/" in filename or "\\" in filename or ".." in Path(filename).parts:
            raise PathTraversalError(
                f"Unsafe filename '{filename}': path separators and '..' are not allowed."
            )

        extension = Path(filename).suffix.lower()
        allowed = ALLOWED_EXTENSIONS[asset_type]
        if extension not in allowed:
            raise InvalidFileExtensionError(
                f"File extension '{extension or '(none)'}' is not allowed for '{asset_type}'. "
                f"Allowed: {', '.join(sorted(allowed))}"
            )
        return extension

    @staticmethod
    def _build_unique_filename(extension: str, prefix: str | None = None) -> str:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        unique_token = uuid4().hex[:12]
        if prefix:
            safe_prefix = _SAFE_PREFIX_PATTERN.sub("_", prefix).strip("_")
            if safe_prefix:
                return f"{safe_prefix}_{timestamp}_{unique_token}{extension}"
        return f"{timestamp}_{unique_token}{extension}"
