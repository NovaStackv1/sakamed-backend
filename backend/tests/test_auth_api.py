import pytest

from tests.helpers import assert_error

ME_KEYS = {
    "id",
    "role",
    "full_name",
    "phone",
    "default_delivery_address",
    "consent_accepted",
    "pharmacy_status",
    "rejection_reason",
}


def test_me_requires_a_token(client, live):
    assert_error(client.get("/api/v1/me"), 401, "unauthorized")


def test_patch_me_requires_a_token(client, live):
    assert_error(client.patch("/api/v1/me", json={"phone": "+254700000000"}), 401, "unauthorized")


def test_garbage_token_is_rejected(client, live):
    response = client.get("/api/v1/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert_error(response, 401, "unauthorized")


def test_wrong_scheme_is_rejected(client, live):
    response = client.get("/api/v1/me", headers={"Authorization": "Basic abc123"})
    assert_error(response, 401, "unauthorized")


def test_patient_profile_and_contract_shape(client, demo_headers):
    response = client.get("/api/v1/me", headers=demo_headers("patient"))
    assert response.status_code == 200
    body = response.json()
    assert set(body) == ME_KEYS  # the frontend depends on exactly these fields
    assert body["role"] == "patient"
    assert body["pharmacy_status"] is None


@pytest.mark.parametrize(
    "account, status",
    [("pharmacy01", "approved"), ("pharmacy11", "pending"), ("pharmacy12", "rejected")],
)
def test_pharmacy_status_is_reported(client, demo_headers, account, status):
    body = client.get("/api/v1/me", headers=demo_headers(account)).json()
    assert body["role"] == "pharmacy"
    assert body["pharmacy_status"] == status
    assert bool(body["rejection_reason"]) == (status == "rejected")


def test_admin_role(client, demo_headers):
    assert client.get("/api/v1/me", headers=demo_headers("admin")).json()["role"] == "admin"


def test_new_signup_becomes_a_patient(client, temp_patient):
    """Proves the signup trigger: role is patient and the name comes from signup data."""
    body = client.get("/api/v1/me", headers=temp_patient["headers"]).json()
    assert body["role"] == "patient"
    assert body["full_name"] == "Pytest User"
    assert body["consent_accepted"] is False
    assert body["pharmacy_status"] is None


def test_phone_update_is_saved_and_keeps_name(client, temp_patient):
    headers = temp_patient["headers"]
    response = client.patch("/api/v1/me", headers=headers, json={"phone": "+254700000000"})
    assert response.status_code == 200
    body = client.get("/api/v1/me", headers=headers).json()
    assert body["phone"] == "+254700000000"
    assert body["full_name"] == "Pytest User"  # partial update did not wipe it


def test_consent_is_recorded(client, temp_patient):
    response = client.patch(
        "/api/v1/me", headers=temp_patient["headers"], json={"consent_accepted": True}
    )
    assert response.status_code == 200
    assert response.json()["consent_accepted"] is True


def test_role_cannot_be_changed_through_the_api(client, temp_patient):
    headers = temp_patient["headers"]
    assert_error(
        client.patch("/api/v1/me", headers=headers, json={"role": "admin"}), 422, "validation_error"
    )
    assert client.get("/api/v1/me", headers=headers).json()["role"] == "patient"


def test_invalid_phone_is_rejected(client, temp_patient):
    response = client.patch("/api/v1/me", headers=temp_patient["headers"], json={"phone": "abc"})
    assert_error(response, 422, "validation_error")


def test_empty_patch_changes_nothing(client, temp_patient):
    response = client.patch("/api/v1/me", headers=temp_patient["headers"], json={})
    assert response.status_code == 200
    assert response.json()["full_name"] == "Pytest User"
