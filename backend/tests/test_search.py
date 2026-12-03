"""Router tests for nearby pharmacy search and pharmacy detail endpoints."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.errors import register_error_handlers
from core.security import CurrentUser, get_current_user
from routers import search as search_router


def _make_client(user: CurrentUser) -> TestClient:
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(search_router.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app, raise_server_exceptions=False)


def _patient() -> CurrentUser:
    return CurrentUser(id=str(uuid4()), role="patient", full_name="Demo Patient", phone=None)


def _pharmacy_user() -> CurrentUser:
    return CurrentUser(id=str(uuid4()), role="pharmacy", full_name="Pharmacy Owner", phone=None)


def test_nearby_search_passes_lng_first_ranks_and_flags_stale(monkeypatch: pytest.MonkeyPatch):
    med_a = uuid4()
    med_b = uuid4()
    pharm_far_two = uuid4()
    pharm_near_one = uuid4()
    now = datetime.now(UTC)
    captured_params: list[tuple] = []

    def fake_query_all(_query: str, params=None) -> list[dict]:
        captured_params.append(params)
        return [
            {
                "pharmacy_id": pharm_near_one,
                "pharmacy_name": "Near One Pharmacy",
                "distance_km": 0.85,
                "lat": 0.051,
                "lng": 37.651,
                "phone": "+254700000001",
                "offers_delivery": True,
                "delivery_fee": 100,
                "medicine_id": med_a,
                "generic_name": "Amoxicillin",
                "strength": "500mg",
                "stock_status": "in_stock",
                "price": 350,
                "updated_at": now - timedelta(hours=2),
            },
            {
                "pharmacy_id": pharm_far_two,
                "pharmacy_name": "Full Basket Pharmacy",
                "distance_km": 2.4,
                "lat": 0.06,
                "lng": 37.66,
                "phone": "+254700000002",
                "offers_delivery": False,
                "delivery_fee": 0,
                "medicine_id": med_a,
                "generic_name": "Amoxicillin",
                "strength": "500mg",
                "stock_status": "low",
                "price": 340,
                "updated_at": now - timedelta(hours=72),
            },
            {
                "pharmacy_id": pharm_far_two,
                "pharmacy_name": "Full Basket Pharmacy",
                "distance_km": 2.4,
                "lat": 0.06,
                "lng": 37.66,
                "phone": "+254700000002",
                "offers_delivery": False,
                "delivery_fee": 0,
                "medicine_id": med_b,
                "generic_name": "Paracetamol",
                "strength": "500mg",
                "stock_status": "in_stock",
                "price": 50,
                "updated_at": now - timedelta(hours=1),
            },
        ]

    monkeypatch.setattr(search_router, "query_all", fake_query_all)
    client = _make_client(_patient())

    response = client.get(
        "/api/v1/pharmacies/nearby",
        params={"medicine": [str(med_a), str(med_b)], "lat": 0.05, "lng": 37.65, "radius": 5},
    )

    assert response.status_code == 200
    assert captured_params[0] == (37.65, 0.05, [str(med_a), str(med_b)], 37.65, 0.05, 5.0)

    pharmacies = response.json()["pharmacies"]
    assert [p["id"] for p in pharmacies] == [str(pharm_far_two), str(pharm_near_one)]
    assert pharmacies[0]["items"][0]["is_stale"] is True
    assert pharmacies[0]["items"][1]["is_stale"] is False
    assert pharmacies[1]["items"][0]["is_stale"] is False


def test_nearby_search_empty_result_returns_empty_list(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(search_router, "query_all", lambda _q, _p=None: [])
    client = _make_client(_patient())

    response = client.get("/api/v1/pharmacies/nearby", params={"medicine": str(uuid4())})
    assert response.status_code == 200
    assert response.json() == {"pharmacies": []}


def test_nearby_search_rejects_pharmacy_role_and_bad_coordinates():
    pharmacy_client = _make_client(_pharmacy_user())
    forbidden = pharmacy_client.get("/api/v1/pharmacies/nearby", params={"medicine": str(uuid4())})
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "forbidden"

    patient_client = _make_client(_patient())
    invalid = patient_client.get(
        "/api/v1/pharmacies/nearby",
        params={"medicine": str(uuid4()), "lat": 95.0, "radius": -1},
    )
    assert invalid.status_code == 422


def test_get_pharmacy_detail_returns_404_when_missing_or_unapproved(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(search_router, "query_one", lambda _q, _p=None: None)
    client = _make_client(_patient())

    response = client.get(f"/api/v1/pharmacies/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_get_pharmacy_detail_returns_profile_and_items(monkeypatch: pytest.MonkeyPatch):
    pharmacy_id = uuid4()
    med_id = uuid4()
    now = datetime.now(UTC)

    monkeypatch.setattr(
        search_router,
        "query_one",
        lambda _q, _p=None: {
            "id": pharmacy_id,
            "name": "Nchiru Care Pharmacy",
            "address": "Opposite University Gate",
            "phone": "+254700111222",
            "lat": 0.05,
            "lng": 37.65,
            "opening_hours": "Mon-Sat 08:00-20:00",
            "offers_delivery": True,
            "delivery_fee": 80,
        },
    )
    monkeypatch.setattr(
        search_router,
        "query_all",
        lambda _q, _p=None: [
            {
                "medicine_id": med_id,
                "generic_name": "Amoxicillin",
                "strength": "500mg",
                "form": "capsule",
                "requires_prescription": True,
                "status": "in_stock",
                "price": 300,
                "updated_at": now - timedelta(hours=60),
            }
        ],
    )

    client = _make_client(_patient())
    response = client.get(f"/api/v1/pharmacies/{pharmacy_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(pharmacy_id)
    assert body["items"][0]["name"] == "Amoxicillin 500mg"
    assert body["items"][0]["requires_prescription"] is True
    assert body["items"][0]["is_stale"] is True
