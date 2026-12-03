import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from core.errors import register_error_handlers
from core.security import require_approved_pharmacy, require_role
from tests.helpers import assert_error

rbac_app = FastAPI()
register_error_handlers(rbac_app)


@rbac_app.get("/patient-only")
def patient_only(user=Depends(require_role("patient"))):
    return {"role": user.role}


@rbac_app.get("/pharmacy-only")
def pharmacy_only(user=Depends(require_role("pharmacy"))):
    return {"role": user.role}


@rbac_app.get("/admin-only")
def admin_only(user=Depends(require_role("admin"))):
    return {"role": user.role}


@rbac_app.get("/approved-pharmacy")
def approved_pharmacy(ctx=Depends(require_approved_pharmacy)):
    return {"pharmacy_id": ctx.pharmacy_id}


@pytest.fixture(scope="module")
def rbac_client():
    return TestClient(rbac_app, raise_server_exceptions=False)


def test_no_token_is_unauthorized(rbac_client, live):
    assert_error(rbac_client.get("/patient-only"), 401, "unauthorized")


@pytest.mark.parametrize(
    "account, route",
    [("patient", "/patient-only"), ("pharmacy01", "/pharmacy-only"), ("admin", "/admin-only")],
)
def test_right_role_is_allowed(rbac_client, demo_headers, account, route):
    assert rbac_client.get(route, headers=demo_headers(account)).status_code == 200


@pytest.mark.parametrize(
    "account, route",
    [
        ("pharmacy01", "/patient-only"),
        ("admin", "/patient-only"),
        ("patient", "/pharmacy-only"),
        ("admin", "/pharmacy-only"),
        ("patient", "/admin-only"),
        ("pharmacy01", "/admin-only"),
    ],
)
def test_wrong_role_is_forbidden(rbac_client, demo_headers, account, route):
    assert_error(rbac_client.get(route, headers=demo_headers(account)), 403, "forbidden")


def test_approved_pharmacy_receives_its_pharmacy_id(rbac_client, demo_headers):
    response = rbac_client.get("/approved-pharmacy", headers=demo_headers("pharmacy01"))
    assert response.status_code == 200
    assert response.json()["pharmacy_id"]


@pytest.mark.parametrize("account", ["pharmacy11", "pharmacy12"])
def test_pending_or_rejected_pharmacy_is_blocked(rbac_client, demo_headers, account):
    response = rbac_client.get("/approved-pharmacy", headers=demo_headers(account))
    assert_error(response, 403, "pharmacy_not_approved")


def test_patient_cannot_use_pharmacy_routes(rbac_client, demo_headers):
    assert_error(
        rbac_client.get("/approved-pharmacy", headers=demo_headers("patient")), 403, "forbidden"
    )
