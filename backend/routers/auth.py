from fastapi import APIRouter, Depends
from psycopg import sql

from core.db import execute, query_one
from core.errors import AppError
from core.rate_limit import rate_limit
from core.security import CurrentUser, get_current_user
from schemas.auth import (
    AuthResponse,
    AuthUserSummary,
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    MeResponse,
    MessageResponse,
    MeUpdate,
    RefreshRequest,
    RegisterRequest,
)
from services.auth_service import (
    AuthTokens,
    change_password,
    login_user,
    logout_session,
    refresh_session,
    register_user,
)

router = APIRouter(tags=["account"])

ME_QUERY = """
    select p.id, p.role, p.full_name, p.phone, p.default_delivery_address,
           (p.consent_accepted_at is not null) as consent_accepted,
           ph.status as pharmacy_status,
           ph.rejection_reason
    from profiles p
    left join pharmacies ph on ph.owner_id = p.id
    where p.id = %s
"""


def _auth_response(bundle: AuthTokens) -> AuthResponse:
    return AuthResponse(
        access_token=bundle.access_token,
        refresh_token=bundle.refresh_token,
        expires_in=bundle.expires_in,
        user=AuthUserSummary(
            id=bundle.user.id,
            email=bundle.user.email,
            role=bundle.user.role,
            full_name=bundle.user.full_name,
            phone=bundle.user.phone,
        ),
    )


def _load_me(user_id: str) -> dict:
    row = query_one(ME_QUERY, (user_id,))
    if row is None:
        raise AppError("not_found", "Profile not found", 404)
    return row


@router.post(
    "/auth/register",
    response_model=AuthResponse,
    status_code=201,
    dependencies=[Depends(rate_limit("auth_register"))],
)
def register(payload: RegisterRequest) -> AuthResponse:
    bundle = register_user(
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        phone=payload.phone,
        role=payload.role,
    )
    return _auth_response(bundle)


@router.post(
    "/auth/login",
    response_model=AuthResponse,
    dependencies=[Depends(rate_limit("auth_login"))],
)
def login(payload: LoginRequest) -> AuthResponse:
    bundle = login_user(email=payload.email, password=payload.password)
    return _auth_response(bundle)


@router.post(
    "/auth/refresh",
    response_model=AuthResponse,
    dependencies=[Depends(rate_limit("auth_refresh"))],
)
def refresh(payload: RefreshRequest) -> AuthResponse:
    bundle = refresh_session(raw_refresh_token=payload.refresh_token)
    return _auth_response(bundle)


@router.post("/auth/logout", response_model=MessageResponse)
def logout(
    payload: LogoutRequest,
    user: CurrentUser = Depends(get_current_user),
) -> MessageResponse:
    logout_session(
        raw_refresh_token=payload.refresh_token,
        user_id=user.id,
        all_sessions=payload.all_sessions,
    )
    return MessageResponse(message="Logged out successfully.")


@router.post("/auth/change-password", response_model=MessageResponse)
def update_password(
    payload: ChangePasswordRequest,
    user: CurrentUser = Depends(get_current_user),
) -> MessageResponse:
    change_password(
        user_id=user.id,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )
    return MessageResponse(message="Password updated. Please sign in again on other devices.")


@router.get("/me", response_model=MeResponse)
def get_me(user: CurrentUser = Depends(get_current_user)):
    return _load_me(user.id)


@router.patch("/me", response_model=MeResponse)
def update_me(payload: MeUpdate, user: CurrentUser = Depends(get_current_user)):
    data = payload.model_dump(exclude_unset=True)
    consent = data.pop("consent_accepted", None)

    # Column names come from our own model fields, never from user input.
    assignments = [sql.SQL("{} = %s").format(sql.Identifier(column)) for column in data]
    params = list(data.values())
    if consent:
        assignments.append(sql.SQL("consent_accepted_at = coalesce(consent_accepted_at, now())"))

    if assignments:
        query = sql.SQL("update profiles set {} where id = %s").format(
            sql.SQL(", ").join(assignments)
        )
        execute(query, (*params, user.id))

    return _load_me(user.id)
