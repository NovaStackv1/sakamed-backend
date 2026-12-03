from fastapi import APIRouter, Depends
from psycopg import sql

from core.db import execute, query_one
from core.errors import AppError
from core.security import CurrentUser, get_current_user
from schemas.auth import MeResponse, MeUpdate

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


def _load_me(user_id: str) -> dict:
    row = query_one(ME_QUERY, (user_id,))
    if row is None:
        raise AppError("not_found", "Profile not found", 404)
    return row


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
