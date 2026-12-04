import logging
from dataclasses import dataclass

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from psycopg import errors as pg_errors

from core.config import settings
from core.db import execute, query_one
from core.errors import AppError

logger = logging.getLogger("sakamed")

bearer_scheme = HTTPBearer(auto_error=False)
ALLOWED_ALGORITHMS = {"HS256", "ES256", "RS256"}

_jwks_client: PyJWKClient | None = None


@dataclass(frozen=True)
class CurrentUser:
    id: str
    role: str
    full_name: str | None
    phone: str | None


@dataclass(frozen=True)
class PharmacyContext:
    user: CurrentUser
    pharmacy_id: str


def _supabase_url() -> str:
    # Settings default to "" so the app can deploy before keys exist.
    # Fail clearly the first time a login is actually checked.
    url = settings.supabase_url.rstrip("/")
    if not url:
        logger.error("SUPABASE_URL is not set")
        raise AppError("internal_error", "Server login settings are incomplete", 500)
    return url


def _get_jwks_client() -> PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = PyJWKClient(
            f"{_supabase_url()}/auth/v1/.well-known/jwks.json",
            cache_keys=True,
            lifespan=3600,
        )
    return _jwks_client


def _decode_token(token: str) -> dict:
    issuer = f"{_supabase_url()}/auth/v1"
    try:
        algorithm = jwt.get_unverified_header(token).get("alg")
        if algorithm not in ALLOWED_ALGORITHMS:
            raise AppError("unauthorized", "Unsupported token type", 401)

        if algorithm == "HS256":  # legacy Supabase projects: shared secret
            if not settings.supabase_jwt_secret:
                logger.error("Token is HS256 but SUPABASE_JWT_SECRET is not set")
                raise AppError("internal_error", "Server login settings are incomplete", 500)
            key = settings.supabase_jwt_secret
        else:  # newer projects: public key from Supabase's JWKS endpoint
            key = _get_jwks_client().get_signing_key_from_jwt(token).key

        return jwt.decode(
            token,
            key,
            algorithms=[algorithm],
            audience="authenticated",
            issuer=issuer,
        )
    except AppError:
        raise
    except jwt.PyJWTError as err:
        raise AppError("unauthorized", "Invalid or expired token", 401) from err


def _load_or_create_profile(user_id: str, claims: dict) -> dict:
    query = "select id, role, full_name, phone from profiles where id = %s"
    row = query_one(query, (user_id,))
    if row:
        return row

    # Self-healing: accept only public signup roles. Admin is provisioned manually.
    meta = claims.get("user_metadata") or {}
    requested_role = meta.get("role")
    role = "pharmacy" if requested_role == "pharmacy" else "patient"
    try:
        execute(
            "insert into profiles (id, role, full_name) values (%s, %s, %s) on conflict (id) do nothing",
            (user_id, role, meta.get("full_name") or meta.get("name")),
        )
    except pg_errors.ForeignKeyViolation as err:
        raise AppError("unauthorized", "Account no longer exists", 401) from err
    return query_one(query, (user_id,))


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError("unauthorized", "Missing bearer token", 401)

    claims = _decode_token(credentials.credentials)
    user_id = claims.get("sub")
    if not user_id:
        raise AppError("unauthorized", "Invalid token", 401)

    profile = _load_or_create_profile(user_id, claims)
    return CurrentUser(
        id=str(profile["id"]),
        role=profile["role"],
        full_name=profile["full_name"],
        phone=profile["phone"],
    )


def require_role(*roles: str):
    """Usage: user = Depends(require_role("pharmacy"))"""

    def checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in roles:
            raise AppError("forbidden", "Your account cannot use this feature", 403)
        return user

    return checker


def require_approved_pharmacy(
    user: CurrentUser = Depends(require_role("pharmacy")),
) -> PharmacyContext:
    """Pharmacy role AND an approved pharmacy. Returns the pharmacy id too."""
    row = query_one("select id, status from pharmacies where owner_id = %s", (user.id,))
    if row is None:
        raise AppError("forbidden", "Register your pharmacy first", 403)
    if row["status"] != "approved":
        raise AppError("pharmacy_not_approved", "Your pharmacy is not approved yet", 403)
    return PharmacyContext(user=user, pharmacy_id=str(row["id"]))
