"""Router tests for delivery order endpoints, isolation, and status transitions."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.errors import register_error_handlers
from core.security import CurrentUser, get_current_user
from routers import orders as orders_router


class _FakeResult:
    def __init__(self, row=None, rows=None) -> None:
        self._row = row
        self._rows = rows or []

    def fetchone(self):
        return self._row

    def fetchall(self):
        return self._rows


class _FakeConnection:
    def __init__(self, handler) -> None:
        self._handler = handler

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query: str, params=None):
        return self._handler(query, params)


class _FakePool:
    def __init__(self, handler) -> None:
        self._handler = handler

    def connection(self):
        return _FakeConnection(self._handler)


def _make_client(user: CurrentUser) -> TestClient:
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(orders_router.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app, raise_server_exceptions=False)


def test_create_order_rejects_partial_coordinates():
    patient = CurrentUser(id=str(uuid4()), role="patient", full_name="Patient", phone=None)
    client = _make_client(patient)

    response = client.post(
        "/api/v1/orders",
        json={
            "pharmacy_id": str(uuid4()),
            "items": [{"medicine_id": str(uuid4()), "quantity": 1}],
            "delivery_address": "Gate B",
            "delivery_lat": 0.05,
            "patient_phone": "+254700000000",
        },
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_create_order_succeeds_and_captures_price(monkeypatch: pytest.MonkeyPatch):
    patient_id = uuid4()
    pharmacy_id = uuid4()
    med_id = uuid4()
    order_id = uuid4()
    item_id = uuid4()
    now = datetime.now(UTC)
    patient = CurrentUser(id=str(patient_id), role="patient", full_name="Patient", phone=None)
    inserted: dict[str, tuple] = {}

    def handle_sql(query: str, params=None):
        if "FROM public.pharmacies" in query:
            return _FakeResult(
                row={
                    "id": pharmacy_id,
                    "status": "approved",
                    "offers_delivery": True,
                    "delivery_fee": 100.0,
                }
            )
        if "FROM public.inventory" in query:
            return _FakeResult(
                rows=[
                    {
                        "medicine_id": med_id,
                        "generic_name": "Paracetamol",
                        "strength": "500mg",
                        "requires_prescription": False,
                        "status": "in_stock",
                        "price": 50.0,
                    }
                ]
            )
        if "INSERT INTO public.orders" in query:
            inserted["order"] = params
            return _FakeResult(row={"id": order_id})
        if "INSERT INTO public.order_items" in query:
            inserted["item"] = params
            return _FakeResult()
        if "FROM public.orders o" in query:
            return _FakeResult(
                row={
                    "id": order_id,
                    "patient_id": patient_id,
                    "pharmacy_id": pharmacy_id,
                    "pharmacy_name": "Sample Pharmacy",
                    "pharmacy_owner_id": uuid4(),
                    "delivery_fee": 100.0,
                    "status": "requested",
                    "delivery_address": "Gate B",
                    "patient_phone": "+254700000000",
                    "prescription_image_url": None,
                    "notes": None,
                    "created_at": now,
                }
            )
        if "FROM public.order_items oi" in query:
            return _FakeResult(
                rows=[
                    {
                        "id": item_id,
                        "order_id": order_id,
                        "medicine_id": med_id,
                        "generic_name": "Paracetamol",
                        "strength": "500mg",
                        "quantity": 3,
                        "price_at_order": 50.0,
                    }
                ]
            )
        raise AssertionError(f"Unexpected query: {query}")

    monkeypatch.setattr(orders_router, "get_pool", lambda: _FakePool(handle_sql))
    client = _make_client(patient)

    response = client.post(
        "/api/v1/orders",
        json={
            "pharmacy_id": str(pharmacy_id),
            "items": [{"medicine_id": str(med_id), "quantity": 3}],
            "delivery_address": "Gate B",
            "patient_phone": "+254700000000",
        },
    )

    assert response.status_code == 201
    assert inserted["order"][-1] == 100.0
    assert inserted["item"] == (str(order_id), str(med_id), 3, 50.0)
    body = response.json()
    assert body["id"] == str(order_id)
    assert body["status"] == "requested"
    assert body["delivery_fee"] == 100.0
    assert body["total_amount"] == 250.0
    assert body["items"][0]["price_at_order"] == 50.0


def test_get_order_detail_hides_other_users_orders(monkeypatch: pytest.MonkeyPatch):
    other_patient_id = uuid4()
    caller = CurrentUser(id=str(uuid4()), role="patient", full_name="Other", phone=None)

    monkeypatch.setattr(
        orders_router,
        "query_one",
        lambda _q, _p=None: {
            "id": uuid4(),
            "patient_id": other_patient_id,
            "pharmacy_id": uuid4(),
            "pharmacy_name": "Sample Pharmacy",
            "pharmacy_owner_id": uuid4(),
            "delivery_fee": 100.0,
            "status": "requested",
            "delivery_address": "Gate B",
            "patient_phone": "+254700000000",
            "prescription_image_url": None,
            "notes": None,
            "created_at": datetime.now(UTC),
        },
    )
    client = _make_client(caller)

    response = client.get(f"/api/v1/orders/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_update_order_status_accepts_and_rejects_invalid_moves(monkeypatch: pytest.MonkeyPatch):
    order_id = uuid4()
    patient_id = uuid4()
    pharmacy_owner_id = uuid4()
    pharmacy_id = uuid4()
    now = datetime.now(UTC)
    current_status = {"value": "requested"}

    def handle_sql(query: str, params=None):
        if "FOR UPDATE OF o" in query or "FROM public.orders o" in query:
            return _FakeResult(
                row={
                    "id": order_id,
                    "patient_id": patient_id,
                    "pharmacy_id": pharmacy_id,
                    "pharmacy_name": "Sample Pharmacy",
                    "pharmacy_owner_id": pharmacy_owner_id,
                    "delivery_fee": 100.0,
                    "status": current_status["value"],
                    "delivery_address": "Gate B",
                    "patient_phone": "+254700000000",
                    "prescription_image_url": None,
                    "notes": None,
                    "created_at": now,
                }
            )
        if "UPDATE public.orders SET status" in query:
            current_status["value"] = params[0]
            return _FakeResult()
        if "FROM public.order_items oi" in query:
            return _FakeResult(rows=[])
        raise AssertionError(f"Unexpected query: {query}")

    monkeypatch.setattr(orders_router, "get_pool", lambda: _FakePool(handle_sql))

    pharmacy_client = _make_client(
        CurrentUser(id=str(pharmacy_owner_id), role="pharmacy", full_name="Owner", phone=None)
    )
    ok = pharmacy_client.patch(f"/api/v1/orders/{order_id}/status", json={"status": "accepted"})
    assert ok.status_code == 200
    assert ok.json()["status"] == "accepted"

    patient_client = _make_client(
        CurrentUser(id=str(patient_id), role="patient", full_name="Patient", phone=None)
    )
    bad = patient_client.patch(f"/api/v1/orders/{order_id}/status", json={"status": "cancelled"})
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_status_transition"


def test_list_orders_scopes_by_caller_role(monkeypatch: pytest.MonkeyPatch):
    seen: list[tuple[str, tuple]] = []

    def fake_query_all(query: str, params=None) -> list[dict]:
        seen.append((query, params))
        return []

    monkeypatch.setattr(orders_router, "query_all", fake_query_all)
    patient_id = UUID(str(uuid4()))
    client = _make_client(
        CurrentUser(id=str(patient_id), role="patient", full_name="Patient", phone=None)
    )

    response = client.get("/api/v1/orders")
    assert response.status_code == 200
    assert response.json() == {"orders": []}
    assert "o.patient_id = %s" in seen[0][0]
    assert seen[0][1] == (str(patient_id),)
