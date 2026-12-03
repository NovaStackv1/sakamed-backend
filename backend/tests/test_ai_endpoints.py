import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from core.config import settings
from core.errors import AppError
from main import app
from routers import ai as ai_router
from services.medicine_catalog import Medicine
from services.prescription_reader import ExtractedItem, ExtractedPrescription

CATALOG = [
    Medicine("a2c4", "amoxicillin", ("Amoxil",), "500mg", "capsule", True),
    Medicine("b3d5", "paracetamol", ("Panadol",), "500mg", "tablet", False),
]


class FakeUser:
    id = "test-patient"
    role = "patient"


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setattr(settings, "ai_stub_mode", False)
    monkeypatch.setattr(ai_router, "get_catalog", lambda: CATALOG)
    monkeypatch.setattr(ai_router, "find_in_stock_alternatives", lambda medicine: [])
    app.dependency_overrides[ai_router.patient_only] = lambda: FakeUser()
    yield
    app.dependency_overrides.clear()


client = TestClient(app)


def png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (60, 40), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def upload(content=None, content_type="image/png"):
    return client.post(
        "/api/v1/prescriptions/extract",
        files={"image": ("rx.png", content or png_bytes(), content_type)},
    )


def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_search_finds_brand_name():
    response = client.get("/api/v1/medicines/search", params={"q": "panadol"})
    assert response.status_code == 200
    assert response.json()["matches"][0]["name"] == "Paracetamol 500mg"


def test_search_too_short_is_validation_error():
    response = client.get("/api/v1/medicines/search", params={"q": "a"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_prescription_extract_matches_and_needs_review(monkeypatch):
    fake = ExtractedPrescription(
        items=[
            ExtractedItem(raw_text="Amox 500 tds", name="Amox", strength="500mg", quantity=21),
            ExtractedItem(raw_text="??? 10mg", name="Qwzxv", strength="10mg"),
        ]
    )
    monkeypatch.setattr(ai_router, "read_prescription", lambda *_: fake)

    body = upload().json()

    assert body["needs_review"] is True
    assert body["items"][0]["medicine_id"] == "a2c4"
    assert body["items"][0]["quantity"] == 21
    assert body["items"][1]["medicine_id"] is None  # unmatched: patient edits it
    assert body["items"][1]["name"] == "Qwzxv"


def test_prescription_rejects_non_image():
    response = upload(b"not an image", "application/pdf")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_prescription_rejects_corrupt_image():
    response = upload(b"not really a png", "image/png")
    assert response.status_code == 400


def test_ai_failure_returns_ai_unavailable(monkeypatch):
    def boom(*_):
        raise AppError("ai_unavailable", "down", 503)

    monkeypatch.setattr(ai_router, "read_prescription", boom)
    response = upload()
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ai_unavailable"


def test_stub_mode_returns_sample(monkeypatch):
    monkeypatch.setattr(settings, "ai_stub_mode", True)
    body = upload().json()
    assert body["items"][0]["name"] == "Amoxicillin 500mg"


def test_search_with_no_match_returns_empty_list():
    response = client.get("/api/v1/medicines/search", params={"q": "zzzz"})
    assert response.status_code == 200
    body = response.json()
    assert body["matches"] == []
    assert body["alternatives"] == []


def test_search_stub_mode_returns_sample(monkeypatch):
    monkeypatch.setattr(settings, "ai_stub_mode", True)
    response = client.get("/api/v1/medicines/search", params={"q": "panadol"})
    assert response.status_code == 200
    assert response.json()["matches"][0]["name"] == "Paracetamol 500mg"
