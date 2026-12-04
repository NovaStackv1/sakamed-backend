import uuid

import pytest

from core.config import settings
from core.db import execute
from core.rate_limit import limiter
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


def test_me_requires_a_token(client):
    assert_error(client.get("/api/v1/me"), 401, "unauthorized")


def test_patch_me_requires_a_token(client):
    assert_error(client.patch("/api/v1/me", json={"phone": "+254700000000"}), 401, "unauthorized")


def test_garbage_token_is_rejected(client):
    response = client.get("/api/v1/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert_error(response, 401, "unauthorized")


def test_wrong_scheme_is_rejected(client):
    response = client.get("/api/v1/me", headers={"Authorization": "Basic abc123"})
    assert_error(response, 401, "unauthorized")


def test_register_rejects_admin_role(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"admin-attempt-{uuid.uuid4().hex[:8]}@sakamed.test",
            "password": "StrongPassword123",
            "full_name": "Blocked Admin",
            "role": "admin",
        },
    )
    assert_error(response, 422, "validation_error")


def test_register_rejects_short_password(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"short-{uuid.uuid4().hex[:8]}@sakamed.test",
            "password": "short",
            "full_name": "Short Pass",
        },
    )
    assert_error(response, 422, "validation_error")


def test_register_duplicate_email_returns_conflict(client, temp_patient):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": temp_patient["email"].upper(),
            "password": "AnotherStrongPassword123",
            "full_name": "Duplicate User",
        },
    )
    assert_error(response, 409, "conflict")


def test_login_succeeds_and_rejects_bad_password(client, temp_patient):
    ok = client.post(
        "/api/v1/auth/login",
        json={"email": temp_patient["email"], "password": temp_patient["password"]},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["token_type"] == "bearer"  # noqa: S105
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["user"]["id"] == temp_patient["id"]

    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"email": temp_patient["email"], "password": "wrong-password"},
    )
    assert_error(bad_pw, 401, "unauthorized")

    unknown = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody-here@sakamed.test", "password": "wrong-password"},
    )
    assert_error(unknown, 401, "unauthorized")


def test_refresh_token_rotation_and_reuse_detection(client, temp_patient):
    first_refresh = temp_patient["refresh_token"]

    rotated = client.post("/api/v1/auth/refresh", json={"refresh_token": first_refresh})
    assert rotated.status_code == 200, rotated.text
    rotated_body = rotated.json()
    second_refresh = rotated_body["refresh_token"]
    assert second_refresh != first_refresh

    # Reusing the old refresh token triggers family revocation and fails.
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": first_refresh})
    assert_error(reused, 401, "unauthorized")

    # Even the descendant token in that compromised family is now revoked.
    compromised_family = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": second_refresh},
    )
    assert_error(compromised_family, 401, "unauthorized")


def test_logout_revokes_refresh_token(client, temp_patient):
    logout = client.post(
        "/api/v1/auth/logout",
        headers=temp_patient["headers"],
        json={"refresh_token": temp_patient["refresh_token"]},
    )
    assert logout.status_code == 200

    refreshed = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": temp_patient["refresh_token"]},
    )
    assert_error(refreshed, 401, "unauthorized")


def test_change_password_updates_credentials_and_revokes_refresh(client, temp_patient):
    new_password = f"NewPw-{uuid.uuid4().hex}"

    wrong = client.post(
        "/api/v1/auth/change-password",
        headers=temp_patient["headers"],
        json={"current_password": "not-the-password", "new_password": new_password},
    )
    assert_error(wrong, 401, "unauthorized")

    changed = client.post(
        "/api/v1/auth/change-password",
        headers=temp_patient["headers"],
        json={"current_password": temp_patient["password"], "new_password": new_password},
    )
    assert changed.status_code == 200

    # Existing refresh token was revoked on password change.
    stale_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": temp_patient["refresh_token"]},
    )
    assert_error(stale_refresh, 401, "unauthorized")

    # Old password fails, new password succeeds.
    assert_error(
        client.post(
            "/api/v1/auth/login",
            json={"email": temp_patient["email"], "password": temp_patient["password"]},
        ),
        401,
        "unauthorized",
    )
    relogin = client.post(
        "/api/v1/auth/login",
        json={"email": temp_patient["email"], "password": new_password},
    )
    assert relogin.status_code == 200


def test_disabled_user_token_is_rejected(client, temp_patient):
    execute("UPDATE public.users SET is_active = false WHERE id = %s", (temp_patient["id"],))
    response = client.get("/api/v1/me", headers=temp_patient["headers"])
    assert_error(response, 401, "unauthorized")


def test_login_rate_limit_enforced(client, monkeypatch):
    monkeypatch.setattr(settings, "auth_rate_limit_requests", 2)
    monkeypatch.setattr(settings, "auth_rate_limit_window_seconds", 60)
    limiter.reset()

    for _ in range(2):
        client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@sakamed.test", "password": "wrong-password"},
        )

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@sakamed.test", "password": "wrong-password"},
    )
    assert_error(blocked, 429, "rate_limited")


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
    """Role defaults to patient and full_name comes from registration payload."""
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
