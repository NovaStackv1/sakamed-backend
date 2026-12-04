import os
import uuid

import psycopg
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from core.config import settings
from core.db import execute
from core.rate_limit import limiter
from main import app

load_dotenv()

DEMO_DOMAIN = "sakamed.test"
REQUIRED_ENV = [
    "DATABASE_URL",
    "SEED_DEMO_PASSWORD",
]
_token_cache: dict[str, str] = {}

if not settings.auth_jwt_secret:  # pragma: allowlist secret
    settings.auth_jwt_secret = os.getenv(
        "PYTEST_JWT_SECRET", "local-pytest-jwt-secret-change-me-32bytes"
    )  # noqa: S105


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    limiter.reset()
    yield
    limiter.reset()


def _login(client: TestClient, email: str, password: str) -> dict:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, f"Login failed for {email}: {response.text}"
    return response.json()


@pytest.fixture(scope="session")
def live():
    """Tests that require a running PostgreSQL/PostGIS database depend on this."""
    missing = [name for name in REQUIRED_ENV if not os.getenv(name)]
    if missing:
        pytest.skip("Missing in backend/.env: " + ", ".join(missing))

    try:
        with psycopg.connect(settings.database_url, connect_timeout=3) as conn:
            conn.execute("SELECT 1")
    except psycopg.Error as exc:
        pytest.skip(f"Database is not reachable: {exc}")


@pytest.fixture(scope="session")
def client():
    # raise_server_exceptions=False: an unexpected crash comes back as our
    # contract-shaped 500 body, instead of blowing up inside the test.
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(scope="session")
def demo_headers(live, client):
    """Usage: demo_headers("pharmacy01") returns {"Authorization": "Bearer ..."}"""
    password = os.environ["SEED_DEMO_PASSWORD"]

    def get(name: str) -> dict:
        email = f"{name}@{DEMO_DOMAIN}"
        if email not in _token_cache:
            tokens = _login(client, email, password)
            _token_cache[email] = tokens["access_token"]
        return {"Authorization": f"Bearer {_token_cache[email]}"}

    return get


@pytest.fixture
def temp_patient(live, client):
    """A brand-new patient signup, created for one test and deleted afterwards."""
    email = f"pytest-{uuid.uuid4().hex[:10]}@{DEMO_DOMAIN}"
    password = f"Pw-{uuid.uuid4().hex}"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": "Pytest User",
            "role": "patient",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    user_id = body["user"]["id"]
    try:
        yield {
            "id": user_id,
            "email": email,
            "password": password,
            "access_token": body["access_token"],
            "refresh_token": body["refresh_token"],
            "headers": {"Authorization": f"Bearer {body['access_token']}"},
        }
    finally:
        execute("DELETE FROM public.users WHERE id = %s", (user_id,))


@pytest.fixture
def temp_pharmacy_users(live, client, request):
    """Create two temporary pharmacy users and remove them after the test."""
    users = []

    for _ in range(2):
        email = f"pytest-pharmacy-{uuid.uuid4().hex[:12]}@{DEMO_DOMAIN}"
        password = f"Pw-{uuid.uuid4().hex}"
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": password,
                "full_name": "Pytest Pharmacy",
                "role": "pharmacy",
            },
        )
        assert response.status_code == 201, response.text
        body = response.json()
        user_id = body["user"]["id"]
        request.addfinalizer(
            lambda user_id=user_id: execute("DELETE FROM public.users WHERE id = %s", (user_id,))
        )
        users.append(
            {
                "id": user_id,
                "email": email,
                "headers": {"Authorization": f"Bearer {body['access_token']}"},
            }
        )

    return users
