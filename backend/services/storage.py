"""Local private file storage with HMAC-SHA256 short-lived signed URLs."""

import hashlib
import hmac
import io
import logging
import time
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from PIL import Image, UnidentifiedImageError

from core.config import settings
from core.errors import AppError

logger = logging.getLogger("sakamed.storage")

_ALLOWED_FORMATS = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
    "WEBP": ("webp", "image/webp"),
}
_EXT_TO_MEDIA = {ext: media for ext, media in _ALLOWED_FORMATS.values()}


def _storage_root() -> Path:
    return Path(settings.storage_dir).resolve()


def _signing_key() -> bytes:
    if settings.file_signing_secret:
        secret = settings.file_signing_secret
    elif settings.auth_jwt_secret:
        secret = f"sakamed-files:{settings.auth_jwt_secret}"
    else:
        logger.error("Neither FILE_SIGNING_SECRET nor AUTH_JWT_SECRET is configured")
        raise AppError("internal_error", "Server file signing settings are incomplete", 500)

    if settings.env != "local" and len(secret) < 32:
        logger.error("File signing secret is too short for env=%s", settings.env)
        raise AppError("internal_error", "Server file signing settings are incomplete", 500)
    return secret.encode("utf-8")


def normalize_relative_path(stored_path: str) -> str:
    cleaned = stored_path.strip().lstrip("/")
    if not cleaned or "\\" in cleaned or ".." in Path(cleaned).parts:
        raise AppError("validation_error", "Invalid file path", 400)
    return cleaned


def resolve_storage_path(stored_path: str) -> Path:
    rel = normalize_relative_path(stored_path)
    root = _storage_root()
    target = (root / rel).resolve()
    if root not in target.parents:
        raise AppError("validation_error", "Invalid file path", 400)
    return target


def save_prescription_image(*, user_id: str, raw_bytes: bytes) -> str:
    """Validate an uploaded image and write it to private storage. Returns relative path."""
    if not raw_bytes:
        raise AppError("validation_error", "Uploaded file is empty", 400)
    if len(raw_bytes) > settings.max_upload_bytes:
        raise AppError(
            "validation_error",
            f"Image must be {settings.max_upload_mb} MB or smaller",
            400,
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt not in _ALLOWED_FORMATS:
                raise AppError("validation_error", "Upload a JPEG, PNG, or WebP image", 400)
            img.verify()
    except AppError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as err:
        raise AppError("validation_error", "Uploaded file is not a valid image", 400) from err

    ext, _ = _ALLOWED_FORMATS[fmt]
    rel_path = f"prescriptions/{user_id}/{uuid4().hex}.{ext}"
    target = resolve_storage_path(rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw_bytes)
    return rel_path


def _compute_signature(rel_path: str, expires: int) -> str:
    payload = f"{rel_path}:{expires}".encode()
    return hmac.new(_signing_key(), payload, hashlib.sha256).hexdigest()


def create_signed_url(stored_path: str, expires_in: int | None = None) -> str:
    rel_path = normalize_relative_path(stored_path)
    ttl = expires_in if expires_in is not None else settings.file_url_ttl_seconds
    expires = int(time.time()) + max(1, ttl)
    sig = _compute_signature(rel_path, expires)
    base = settings.public_api_url.rstrip("/")
    encoded_path = quote(rel_path, safe="/")
    return f"{base}/api/v1/files/{encoded_path}?expires={expires}&sig={sig}"


def verify_signed_url(stored_path: str, expires: int, sig: str) -> Path:
    rel_path = normalize_relative_path(stored_path)
    if expires < int(time.time()):
        raise AppError("unauthorized", "File link has expired", 401)
    expected = _compute_signature(rel_path, expires)
    if not hmac.compare_digest(expected, sig):
        raise AppError("unauthorized", "Invalid file signature", 401)

    target = resolve_storage_path(rel_path)
    if not target.is_file():
        raise AppError("not_found", "File not found", 404)
    return target


def media_type_for_path(path: Path) -> str:
    ext = path.suffix.lstrip(".").lower()
    return _EXT_TO_MEDIA.get(ext, "application/octet-stream")
