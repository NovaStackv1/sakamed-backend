"""Authentication service: Argon2id passwords, HS256 access JWTs, and rotating refresh tokens."""

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from psycopg import errors as pg_errors

from core.config import settings
from core.db import get_pool
from core.errors import AppError

logger = logging.getLogger("sakamed.auth")

_hasher = PasswordHasher()
# Used when an email is unknown so login spends comparable CPU time and resists enumeration.
_DUMMY_HASH = _hasher.hash("sakamed-dummy-password-for-timing-parity")


@dataclass(frozen=True)
class AuthUser:
    id: str
    email: str
    role: str
    full_name: str | None
    phone: str | None


@dataclass(frozen=True)
class AuthTokens:
    access_token: str
    refresh_token: str
    expires_in: int
    user: AuthUser


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def _jwt_secret() -> str:
    secret = settings.auth_jwt_secret
    if not secret or (settings.env != "local" and len(secret) < 32):
        logger.error("AUTH_JWT_SECRET is missing or too short for env=%s", settings.env)
        raise AppError("internal_error", "Server authentication settings are incomplete", 500)
    return secret


def create_access_token(user_id: str, role: str) -> tuple[str, int]:
    now = datetime.now(UTC)
    ttl_seconds = max(60, settings.auth_access_token_minutes * 60)
    payload = {
        "sub": user_id,
        "role": role,
        "type": "access",
        "iss": settings.auth_jwt_issuer,
        "aud": settings.auth_jwt_audience,
        "jti": str(uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    token = jwt.encode(payload, _jwt_secret(), algorithm="HS256")
    return token, ttl_seconds


def decode_access_token(token: str) -> dict:
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "HS256":
            raise AppError("unauthorized", "Unsupported token type", 401)
        claims = jwt.decode(
            token,
            _jwt_secret(),
            algorithms=["HS256"],
            audience=settings.auth_jwt_audience,
            issuer=settings.auth_jwt_issuer,
            options={"require": ["sub", "exp", "iat", "iss", "aud"]},
        )
    except AppError:
        raise
    except jwt.PyJWTError as err:
        raise AppError("unauthorized", "Invalid or expired token", 401) from err

    if claims.get("type") != "access" or not claims.get("sub"):
        raise AppError("unauthorized", "Invalid or expired token", 401)
    return claims


def _hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _insert_refresh_token(conn, user_id: str, family_id: str) -> tuple[str, str]:
    raw_token = secrets.token_urlsafe(48)
    token_hash = _hash_refresh_token(raw_token)
    expires_at = datetime.now(UTC) + timedelta(days=max(1, settings.auth_refresh_token_days))
    row = conn.execute(
        """
        INSERT INTO public.refresh_tokens (user_id, family_id, token_hash, expires_at)
        VALUES (%s, %s, %s, %s)
        RETURNING id::text AS id
        """,
        (user_id, family_id, token_hash, expires_at),
    ).fetchone()
    return raw_token, row["id"]


def _issue_bundle(conn, user: AuthUser, family_id: str | None = None) -> AuthTokens:
    access_token, expires_in = create_access_token(user.id, user.role)
    refresh_token, _ = _insert_refresh_token(conn, user.id, family_id or str(uuid4()))
    return AuthTokens(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
        user=user,
    )


def register_user(
    *,
    email: str,
    password: str,
    full_name: str,
    phone: str | None = None,
    role: str = "patient",
) -> AuthTokens:
    if role not in ("patient", "pharmacy"):
        raise AppError("validation_error", "Role must be patient or pharmacy.", 422)

    normalized_email = email.strip().lower()
    password_hash = hash_password(password)

    with get_pool().connection() as conn:
        try:
            with conn.transaction():
                user_row = conn.execute(
                    """
                    INSERT INTO public.users (email, password_hash)
                    VALUES (%s, %s)
                    RETURNING id::text AS id, email
                    """,
                    (normalized_email, password_hash),
                ).fetchone()
                user_id = user_row["id"]
                conn.execute(
                    """
                    INSERT INTO public.profiles (id, role, full_name, phone)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (user_id, role, full_name.strip(), phone),
                )
                user = AuthUser(
                    id=user_id,
                    email=user_row["email"],
                    role=role,
                    full_name=full_name.strip(),
                    phone=phone,
                )
                return _issue_bundle(conn, user)
        except pg_errors.UniqueViolation as err:
            raise AppError(
                "conflict",
                "An account with this email already exists.",
                409,
            ) from err


def login_user(*, email: str, password: str) -> AuthTokens:
    normalized_email = email.strip().lower()

    with get_pool().connection() as conn:
        row = conn.execute(
            """
            SELECT u.id::text AS id, u.email, u.password_hash, u.is_active,
                   p.role, p.full_name, p.phone
            FROM public.users u
            JOIN public.profiles p ON p.id = u.id
            WHERE lower(u.email) = %s
            """,
            (normalized_email,),
        ).fetchone()

        if row is None:
            verify_password(password, _DUMMY_HASH)
            raise AppError("unauthorized", "Invalid email or password", 401)

        if not row["is_active"] or not verify_password(password, row["password_hash"]):
            raise AppError("unauthorized", "Invalid email or password", 401)

        with conn.transaction():
            if _hasher.check_needs_rehash(row["password_hash"]):
                conn.execute(
                    "UPDATE public.users SET password_hash = %s WHERE id = %s",
                    (hash_password(password), row["id"]),
                )
            user = AuthUser(
                id=row["id"],
                email=row["email"],
                role=row["role"],
                full_name=row["full_name"],
                phone=row["phone"],
            )
            return _issue_bundle(conn, user)


def refresh_session(*, raw_refresh_token: str) -> AuthTokens:
    token_hash = _hash_refresh_token(raw_refresh_token)
    now = datetime.now(UTC)

    with get_pool().connection() as conn, conn.transaction():
        token_row = conn.execute(
            """
                SELECT rt.id::text AS id,
                       rt.user_id::text AS user_id,
                       rt.family_id::text AS family_id,
                       rt.expires_at,
                       rt.revoked_at,
                       u.email,
                       u.is_active,
                       p.role,
                       p.full_name,
                       p.phone
                FROM public.refresh_tokens rt
                JOIN public.users u ON u.id = rt.user_id
                JOIN public.profiles p ON p.id = u.id
                WHERE rt.token_hash = %s
                FOR UPDATE OF rt
                """,
            (token_hash,),
        ).fetchone()

        if token_row is None:
            raise AppError("unauthorized", "Invalid or expired refresh token", 401)

        if token_row["revoked_at"] is not None:
            # Reuse of a rotated/revoked token indicates theft; commit family revocation.
            conn.execute(
                """
                UPDATE public.refresh_tokens
                SET revoked_at = now()
                WHERE family_id = %s AND revoked_at IS NULL
                """,
                (token_row["family_id"],),
            )
            logger.warning(
                "Refresh token reuse detected for user=%s family=%s",
                token_row["user_id"],
                token_row["family_id"],
            )
            token_row = None

        if token_row is not None:
            if not token_row["is_active"] or token_row["expires_at"] <= now:
                raise AppError("unauthorized", "Invalid or expired refresh token", 401)

            new_raw_token, new_token_id = _insert_refresh_token(
                conn,
                token_row["user_id"],
                token_row["family_id"],
            )
            conn.execute(
                """
                UPDATE public.refresh_tokens
                SET revoked_at = now(), replaced_by = %s
                WHERE id = %s
                """,
                (new_token_id, token_row["id"]),
            )
            user = AuthUser(
                id=token_row["user_id"],
                email=token_row["email"],
                role=token_row["role"],
                full_name=token_row["full_name"],
                phone=token_row["phone"],
            )
            access_token, expires_in = create_access_token(user.id, user.role)
            return AuthTokens(
                access_token=access_token,
                refresh_token=new_raw_token,
                expires_in=expires_in,
                user=user,
            )

    raise AppError("unauthorized", "Invalid or expired refresh token", 401)


def logout_session(
    *,
    raw_refresh_token: str | None = None,
    user_id: str | None = None,
    all_sessions: bool = False,
) -> None:
    with get_pool().connection() as conn:
        if all_sessions and user_id:
            conn.execute(
                """
                UPDATE public.refresh_tokens
                SET revoked_at = now()
                WHERE user_id = %s AND revoked_at IS NULL
                """,
                (user_id,),
            )
            return

        if raw_refresh_token:
            token_hash = _hash_refresh_token(raw_refresh_token)
            conn.execute(
                """
                UPDATE public.refresh_tokens
                SET revoked_at = now()
                WHERE token_hash = %s AND revoked_at IS NULL
                """,
                (token_hash,),
            )


def change_password(*, user_id: str, current_password: str, new_password: str) -> None:
    with get_pool().connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT password_hash FROM public.users WHERE id = %s FOR UPDATE",
            (user_id,),
        ).fetchone()
        if row is None or not verify_password(current_password, row["password_hash"]):
            raise AppError("unauthorized", "Current password is incorrect", 401)

        conn.execute(
            "UPDATE public.users SET password_hash = %s WHERE id = %s",
            (hash_password(new_password), user_id),
        )
        conn.execute(
            """
                UPDATE public.refresh_tokens
                SET revoked_at = now()
                WHERE user_id = %s AND revoked_at IS NULL
                """,
            (user_id,),
        )
