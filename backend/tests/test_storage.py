"""Tests for private prescription storage and HMAC-signed file downloads."""

import io
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from core.config import settings
from core.errors import AppError, register_error_handlers
from core.security import CurrentUser, get_current_user
from routers import files as files_router
from routers.orders import _resolve_prescription_url
from services import storage
from tests.helpers import assert_error


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "white").save(buf, format="PNG")
    return buf.getvalue()


def _make_client(role: str = "patient") -> TestClient:
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(files_router.router, prefix="/api/v1")
    user = CurrentUser(id=str(uuid4()), role=role, full_name="Test User", phone=None)
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app, raise_server_exceptions=False)


def test_upload_and_signed_download_round_trip(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    monkeypatch.setattr(settings, "file_signing_secret", "test-file-signing-secret-32-bytes!!")
    monkeypatch.setattr(settings, "public_api_url", "http://testserver")

    client = _make_client("patient")
    raw_png = _png_bytes()
    upload = client.post(
        "/api/v1/files/prescriptions",
        files={"image": ("rx.png", raw_png, "image/png")},
    )
    assert upload.status_code == 201, upload.text
    body = upload.json()
    assert body["path"].startswith("prescriptions/")

    parsed = urlparse(body["url"])
    download = client.get(f"{parsed.path}?{parsed.query}")
    assert download.status_code == 200
    assert download.content == raw_png
    assert download.headers["cache-control"] == "private, no-store"
    assert download.headers["x-content-type-options"] == "nosniff"


def test_upload_rejects_pharmacy_role_and_invalid_files(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    monkeypatch.setattr(settings, "file_signing_secret", "test-file-signing-secret-32-bytes!!")

    pharmacy_client = _make_client("pharmacy")
    forbidden = pharmacy_client.post(
        "/api/v1/files/prescriptions",
        files={"image": ("rx.png", _png_bytes(), "image/png")},
    )
    assert_error(forbidden, 403, "forbidden")

    patient_client = _make_client("patient")
    bad_file = patient_client.post(
        "/api/v1/files/prescriptions",
        files={"image": ("rx.txt", b"not an image", "text/plain")},
    )
    assert_error(bad_file, 400, "validation_error")


def test_signed_download_rejects_expired_tampered_and_traversal(
    tmp_path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    monkeypatch.setattr(settings, "file_signing_secret", "test-file-signing-secret-32-bytes!!")

    rel_path = storage.save_prescription_image(user_id=str(uuid4()), raw_bytes=_png_bytes())
    valid_url = storage.create_signed_url(rel_path, expires_in=60)
    parsed = urlparse(valid_url)
    params = parse_qs(parsed.query)

    client = _make_client("patient")

    tampered = client.get(
        parsed.path,
        params={"expires": params["expires"][0], "sig": "0" * 64},
    )
    assert_error(tampered, 401, "unauthorized")

    expired = client.get(
        parsed.path,
        params={"expires": "1", "sig": params["sig"][0]},
    )
    assert_error(expired, 401, "unauthorized")

    with pytest.raises(AppError):
        storage.verify_signed_url("../etc/passwd", expires=9999999999, sig="0" * 64)


def test_order_resolve_prescription_url_signs_relative_paths(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "file_signing_secret", "test-file-signing-secret-32-bytes!!")
    monkeypatch.setattr(settings, "public_api_url", "http://localhost:8000")

    assert _resolve_prescription_url(None) is None
    assert _resolve_prescription_url("https://example.com/rx.jpg") == "https://example.com/rx.jpg"

    signed = _resolve_prescription_url("prescriptions/patient-1/rx.jpg")
    assert signed is not None
    assert signed.startswith("http://localhost:8000/api/v1/files/prescriptions/patient-1/rx.jpg?")
    assert "expires=" in signed and "sig=" in signed
