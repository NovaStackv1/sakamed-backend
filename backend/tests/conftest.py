import os
import uuid

import httpx
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from supabase import create_client

from core.config import settings
from main import app

load_dotenv()

DEMO_DOMAIN = "sakamed.test"
REQUIRED_ENV = [
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "DATABASE_URL",
    "SEED_DEMO_PASSWORD",
]
_token_cache: dict[str, str] = {}


def _login(email: str, password: str) -> str:
    response = httpx.post(
        f"{settings.supabase_url}/auth/v1/token",
        params={"grant_type": "password"},
        headers={"apikey": os.environ["SUPABASE_ANON_KEY"]},
        json={"email": email, "password": password},
        timeout=20,
    )
    assert response.status_code == 200, f"Login failed for {email}: {response.text}"
    return response.json()["access_token"]


@pytest.fixture(scope="session")
def live():
    """Tests that use the real Supabase project depend on this."""
    missing = [name for name in REQUIRED_ENV if not os.getenv(name)]
    if missing:
        pytest.skip("Missing in backend/.env: " + ", ".join(missing))


@pytest.fixture(scope="session")
def client():
    # raise_server_exceptions=False: an unexpected crash comes back as our
    # contract-shaped 500 body, instead of blowing up inside the test.
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(scope="session")
def demo_headers(live):
    """Usage: demo_headers("pharmacy01") returns {"Authorization": "Bearer ..."}"""
    password = os.environ["SEED_DEMO_PASSWORD"]

    def get(name: str) -> dict:
        email = f"{name}@{DEMO_DOMAIN}"
        if email not in _token_cache:
            _token_cache[email] = _login(email, password)
        return {"Authorization": f"Bearer {_token_cache[email]}"}

    return get


@pytest.fixture
def temp_patient(live):
    """A brand-new signup, created for one test and deleted afterwards."""
    admin = create_client(settings.supabase_url, settings.supabase_service_role_key)
    email = f"pytest-{uuid.uuid4().hex[:10]}@{DEMO_DOMAIN}"
    password = f"Pw-{uuid.uuid4().hex}"
    created = admin.auth.admin.create_user(
        {
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"full_name": "Pytest User"},
        }
    )
    user_id = created.user.id
    try:
        yield {"id": user_id, "headers": {"Authorization": f"Bearer {_login(email, password)}"}}
    finally:
        admin.auth.admin.delete_user(user_id)  # the profile row is removed by cascade


@pytest.fixture
def temp_pharmacy_users(live, request):
    """Create two opted-in live pharmacy users and remove them after the test."""
    if os.getenv("RUN_LIVE_TESTS") != "1":
        pytest.skip("Set RUN_LIVE_TESTS=1 to create temporary Supabase users.")

    admin = create_client(settings.supabase_url, settings.supabase_service_role_key)
    users = []

    for _ in range(2):
        email = f"pytest-pharmacy-{uuid.uuid4().hex[:12]}@{DEMO_DOMAIN}"
        password = f"Pw-{uuid.uuid4().hex}"
        created = admin.auth.admin.create_user(
            {
                "email": email,
                "password": password,
                "email_confirm": True,
                "user_metadata": {"full_name": "Pytest Pharmacy"},
            }
        )
        user_id = str(created.user.id)
        request.addfinalizer(lambda user_id=user_id: admin.auth.admin.delete_user(user_id))

        updated_profile = (
            admin.table("profiles")
            .update({"role": "pharmacy"})
            .eq("id", user_id)
            .select("id, role")
            .execute()
        )
        assert updated_profile.data and updated_profile.data[0]["role"] == "pharmacy"

        users.append(
            {
                "id": user_id,
                "headers": {"Authorization": f"Bearer {_login(email, password)}"},
            }
        )

    return users
