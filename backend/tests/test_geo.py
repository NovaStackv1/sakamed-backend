"""Tests for server-side reverse geocoding and coordinate validation."""

from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from core.config import settings
from core.rate_limit import limiter
from core.security import CurrentUser, get_current_user
from main import app
from routers.orders import _build_order_response
from schemas.orders import OrderCreateRequest
from schemas.pharmacies import PharmacyCreate, PharmacyUpdate

client = TestClient(app)


def _fake_user() -> CurrentUser:
    return CurrentUser(
        id=str(uuid4()),
        role="pharmacy",
        full_name="Test Pharmacist",
        phone="+254700000001",
    )


@pytest.fixture(autouse=True)
def reset_state():
    limiter.reset()
    yield
    app.dependency_overrides.clear()
    limiter.reset()


def test_reverse_geocode_requires_auth():
    resp = client.get("/api/v1/geo/reverse", params={"lat": 0.05, "lng": 37.65})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


def test_reverse_geocode_rejects_null_island():
    app.dependency_overrides[get_current_user] = _fake_user
    resp = client.get("/api/v1/geo/reverse", params={"lat": 0.0, "lng": 0.0})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "validation_error"


def test_reverse_geocode_unconfigured_degrades_gracefully(monkeypatch):
    app.dependency_overrides[get_current_user] = _fake_user
    monkeypatch.setattr(settings, "google_maps_api_key", "")
    resp = client.get("/api/v1/geo/reverse", params={"lat": 0.05, "lng": 37.65})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "unconfigured"
    assert body["formatted_address"] is None
    assert body["lat"] == pytest.approx(0.05)
    assert body["lng"] == pytest.approx(37.65)


def test_reverse_geocode_parses_google_v4_response(monkeypatch):
    app.dependency_overrides[get_current_user] = _fake_user
    monkeypatch.setattr(settings, "google_maps_api_key", "test-key")

    def fake_get(url, **kwargs):
        assert "geocode.googleapis.com/v4/geocode/location" in url
        assert kwargs["headers"]["X-Goog-Api-Key"] == "test-key"
        assert kwargs["headers"]["X-Goog-Maps-Solution-ID"] == "gmp_git_agentskills_v1"
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "placeId": "ChIJNchiru123",
                        "formattedAddress": "Nchiru Market, Meru, Kenya",
                    }
                ],
                "plusCode": {"compoundCode": "4PF4+2G Meru, Kenya"},
            },
        )

    monkeypatch.setattr("services.geocoding.httpx.get", fake_get)
    resp = client.get("/api/v1/geo/reverse", params={"lat": 0.135, "lng": 37.705})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["formatted_address"] == "Nchiru Market, Meru, Kenya"
    assert body["plus_code"] == "4PF4+2G Meru, Kenya"
    assert body["place_id"] == "ChIJNchiru123"


def test_reverse_geocode_falls_back_to_classic_rest_on_403(monkeypatch):
    app.dependency_overrides[get_current_user] = _fake_user
    monkeypatch.setattr(settings, "google_maps_api_key", "test-key")
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if "geocode.googleapis.com/v4" in url:
            return httpx.Response(403, json={"error": {"message": "forbidden"}})
        return httpx.Response(
            200,
            json={
                "status": "OK",
                "results": [
                    {
                        "place_id": "ChIJMeru456",
                        "formatted_address": "Meru University Road, Nchiru, Kenya",
                    }
                ],
                "plus_code": {"compound_code": "4PF4+2G Meru"},
            },
        )

    monkeypatch.setattr("services.geocoding.httpx.get", fake_get)
    resp = client.get("/api/v1/geo/reverse", params={"lat": 0.135, "lng": 37.705})
    assert resp.status_code == 200
    assert len(calls) == 2
    body = resp.json()
    assert body["status"] == "ok"
    assert body["formatted_address"] == "Meru University Road, Nchiru, Kenya"
    assert body["place_id"] == "ChIJMeru456"


def test_pharmacy_schemas_reject_null_island():
    with pytest.raises(ValidationError):
        PharmacyCreate(
            name="Nchiru Chemists",
            ppb_license_no="PPB-12345",
            phone="+254700000001",
            address="Nchiru Stage",
            lat=0.0,
            lng=0.0,
            opening_hours="Mon-Sat 8:00-20:00",
            offers_delivery=True,
            delivery_fee=100,
        )

    with pytest.raises(ValidationError):
        PharmacyUpdate(lat=0.0, lng=0.0)


def test_order_schema_rejects_null_island_and_response_includes_coords():
    with pytest.raises(ValidationError):
        OrderCreateRequest(
            pharmacy_id=uuid4(),
            items=[{"medicine_id": uuid4(), "quantity": 1}],
            delivery_address="Gate B Hostel",
            delivery_lat=0.0,
            delivery_lng=0.0,
            patient_phone="+254700000001",
        )

    order = _build_order_response(
        {
            "id": uuid4(),
            "patient_id": uuid4(),
            "pharmacy_id": uuid4(),
            "pharmacy_name": "Meru Pharmacy",
            "status": "requested",
            "delivery_address": "Gate B Hostel",
            "delivery_lat": 0.1351,
            "delivery_lng": 37.7052,
            "pharmacy_lat": 0.1342,
            "pharmacy_lng": 37.7048,
            "patient_phone": "+254700000001",
            "prescription_image_url": None,
            "notes": None,
            "delivery_fee": 100,
            "created_at": datetime.now(UTC),
        },
        [],
    )
    assert order.delivery_lat == pytest.approx(0.1351)
    assert order.delivery_lng == pytest.approx(37.7052)
    assert order.pharmacy_lat == pytest.approx(0.1342)
    assert order.pharmacy_lng == pytest.approx(37.7048)
