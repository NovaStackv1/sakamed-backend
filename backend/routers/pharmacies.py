import logging
from uuid import UUID

from fastapi import APIRouter, Depends
from psycopg import Error as PsycopgError
from psycopg import errors, sql

from core.db import query_all, query_one
from core.errors import AppError
from core.security import CurrentUser, require_role
from schemas.pharmacies import (
    PharmacyAdminAction,
    PharmacyCreate,
    PharmacyList,
    PharmacyOut,
    PharmacyStatus,
    PharmacyUpdate,
)

logger = logging.getLogger("sakamed.pharmacies")

pharmacies_router = APIRouter(prefix="/pharmacies", tags=["pharmacies"])
admin_router = APIRouter(prefix="/admin/pharmacies", tags=["admin-pharmacies"])

PHARMACY_COLUMNS = sql.SQL(
    """
    id::text AS id,
    owner_id::text AS owner_id,
    name,
    ppb_license_no,
    phone,
    address,
    ST_Y(location::geometry) AS lat,
    ST_X(location::geometry) AS lng,
    opening_hours,
    status,
    rejection_reason,
    offers_delivery,
    delivery_fee::int AS delivery_fee,
    created_at::text AS created_at
    """
)


def _database_failure(action: str) -> AppError:
    logger.exception("Database error while %s", action)
    return AppError("internal_error", "Unable to complete the pharmacy request.", 500)


@pharmacies_router.post("", status_code=201, response_model=PharmacyOut)
def register_pharmacy(
    body: PharmacyCreate,
    user: CurrentUser = Depends(require_role("pharmacy")),
) -> PharmacyOut:
    try:
        if query_one("SELECT id FROM public.pharmacies WHERE owner_id = %s", (user.id,)):
            raise AppError("validation_error", "You have already registered a pharmacy.", 422)

        if query_one(
            "SELECT id FROM public.pharmacies WHERE ppb_license_no = %s",
            (body.ppb_license_no,),
        ):
            raise AppError(
                "validation_error",
                "This PPB licence number is already registered.",
                422,
            )

        row = query_one(
            sql.SQL(
                """
            INSERT INTO public.pharmacies (
                owner_id, name, ppb_license_no, phone, address, location,
                opening_hours, offers_delivery, delivery_fee, status
            )
            VALUES (
                %s, %s, %s, %s, %s,
                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                %s, %s, %s, 'pending'
            )
            RETURNING {}
            """
            ).format(PHARMACY_COLUMNS),
            (
                user.id,
                body.name,
                body.ppb_license_no,
                body.phone,
                body.address,
                body.lng,
                body.lat,
                body.opening_hours,
                body.offers_delivery,
                body.delivery_fee,
            ),
        )
    except AppError:
        raise
    except errors.UniqueViolation as exc:
        raise AppError(
            "validation_error",
            "A pharmacy with this owner or PPB licence number already exists.",
            422,
        ) from exc
    except PsycopgError as exc:
        raise _database_failure("registering pharmacy") from exc

    return PharmacyOut.model_validate(row)


@pharmacies_router.get("/me", response_model=PharmacyOut)
def get_my_pharmacy(
    user: CurrentUser = Depends(require_role("pharmacy")),
) -> PharmacyOut:
    try:
        row = query_one(
            sql.SQL(
                """
            SELECT {}
            FROM public.pharmacies
            WHERE owner_id = %s
            """
            ).format(PHARMACY_COLUMNS),
            (user.id,),
        )
    except PsycopgError as exc:
        raise _database_failure("looking up pharmacy") from exc

    if row is None:
        raise AppError("not_found", "Pharmacy not found.", 404)
    return PharmacyOut.model_validate(row)


@pharmacies_router.patch("/me", response_model=PharmacyOut)
def update_my_pharmacy(
    body: PharmacyUpdate,
    user: CurrentUser = Depends(require_role("pharmacy")),
) -> PharmacyOut:
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise AppError("validation_error", "Provide at least one field to update.", 422)
    if any(value is None for key, value in updates.items() if key != "opening_hours"):
        raise AppError("validation_error", "Updated fields cannot be null.", 422)

    columns = {
        "name": "name",
        "phone": "phone",
        "address": "address",
        "opening_hours": "opening_hours",
        "offers_delivery": "offers_delivery",
        "delivery_fee": "delivery_fee",
    }
    assignments = [
        sql.SQL("{} = %s").format(sql.Identifier(columns[key])) for key in updates if key in columns
    ]
    params = [updates[key] for key in updates if key in columns]

    if "lat" in updates or "lng" in updates:
        assignments.append(
            sql.SQL(
                """
            location = ST_SetSRID(
                ST_MakePoint(
                    COALESCE(%s, ST_X(location::geometry)),
                    COALESCE(%s, ST_Y(location::geometry))
                ),
                4326
            )::geography
            """
            )
        )
        params.extend((updates.get("lng"), updates.get("lat")))

    try:
        row = query_one(
            sql.SQL(
                """
            UPDATE public.pharmacies
            SET {}
            WHERE owner_id = %s
            RETURNING {}
            """
            ).format(sql.SQL(", ").join(assignments), PHARMACY_COLUMNS),
            (*params, user.id),
        )
    except PsycopgError as exc:
        raise _database_failure("updating pharmacy") from exc

    if row is None:
        raise AppError("not_found", "Pharmacy not found.", 404)
    return PharmacyOut.model_validate(row)


@admin_router.get("", response_model=PharmacyList)
def list_pharmacies(
    status: PharmacyStatus | None = None,
    _: CurrentUser = Depends(require_role("admin")),
) -> PharmacyList:
    try:
        rows = query_all(
            sql.SQL(
                """
            SELECT {}
            FROM public.pharmacies
            WHERE (%s::text IS NULL OR status = %s)
            ORDER BY created_at ASC
            """
            ).format(PHARMACY_COLUMNS),
            (status, status),
        )
    except PsycopgError as exc:
        raise _database_failure("listing pharmacies") from exc
    return PharmacyList(pharmacies=[PharmacyOut.model_validate(row) for row in rows])


@admin_router.patch("/{pharmacy_id}", response_model=PharmacyOut)
def review_pharmacy(
    pharmacy_id: UUID,
    body: PharmacyAdminAction,
    _: CurrentUser = Depends(require_role("admin")),
) -> PharmacyOut:
    reason = body.reason.strip() if body.reason else None
    if body.action == "reject" and not reason:
        raise AppError("validation_error", "A rejection reason is required.", 422)

    new_status = "approved" if body.action == "approve" else "rejected"
    rejection_reason = None if body.action == "approve" else reason

    try:
        row = query_one(
            sql.SQL(
                """
            UPDATE public.pharmacies
            SET status = %s, rejection_reason = %s
            WHERE id = %s AND status = 'pending'
            RETURNING {}
            """
            ).format(PHARMACY_COLUMNS),
            (new_status, rejection_reason, str(pharmacy_id)),
        )
        if row is None:
            existing = query_one(
                "SELECT id FROM public.pharmacies WHERE id = %s",
                (str(pharmacy_id),),
            )
    except PsycopgError as exc:
        raise _database_failure("reviewing pharmacy") from exc

    if row is None:
        if existing is None:
            raise AppError("not_found", "Pharmacy not found.", 404)
        raise AppError("validation_error", "Only pending pharmacies can be reviewed.", 422)
    return PharmacyOut.model_validate(row)


router = APIRouter()
router.include_router(pharmacies_router)
router.include_router(admin_router)
