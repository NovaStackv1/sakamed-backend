from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from core.db import query_one
from core.errors import AppError
from services.auth_service import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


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


def _load_active_profile(user_id: str) -> dict:
    row = query_one(
        """
        SELECT p.id, p.role, p.full_name, p.phone
        FROM public.profiles p
        JOIN public.users u ON u.id = p.id
        WHERE p.id = %s AND u.is_active = true
        """,
        (user_id,),
    )
    if row is None:
        raise AppError("unauthorized", "Account no longer exists or is disabled", 401)
    return row


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError("unauthorized", "Missing bearer token", 401)

    claims = decode_access_token(credentials.credentials)
    profile = _load_active_profile(str(claims["sub"]))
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
