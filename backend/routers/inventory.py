import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile
from psycopg import Error as PsycopgError
from psycopg import errors

from core.db import execute, query_all, query_one
from core.errors import AppError
from core.security import CurrentUser, require_role
from schemas.inventory import ImportResult, InventoryList, InventoryRow, InventoryUpdate
from services.csv_importer import InvalidCSV, import_rows

logger = logging.getLogger("sakamed.inventory")

router = APIRouter(prefix="/inventory", tags=["inventory"])
MAX_CSV_BYTES = 1024 * 1024
ALLOWED_CSV_TYPES = {"text/csv", "application/vnd.ms-excel", "text/plain"}


def _database_failure(action: str) -> AppError:
    logger.exception("Database error while %s", action)
    return AppError("internal_error", "Unable to complete the inventory request.", 500)


def _pharmacy_for_user(user_id: str) -> dict:
    try:
        pharmacy = query_one(
            "SELECT id::text AS id, status FROM public.pharmacies WHERE owner_id = %s",
            (user_id,),
        )
    except PsycopgError as exc:
        raise _database_failure("looking up pharmacy") from exc

    if pharmacy is None:
        raise AppError("not_found", "Pharmacy not found.", 404)
    return pharmacy


def _require_approved(pharmacy: dict) -> None:
    if pharmacy["status"] != "approved":
        raise AppError("pharmacy_not_approved", "Your pharmacy is not approved yet.", 403)


@router.get("", response_model=InventoryList)
def my_inventory(
    user: CurrentUser = Depends(require_role("pharmacy")),
) -> InventoryList:
    pharmacy = _pharmacy_for_user(user.id)
    if pharmacy["status"] != "approved":
        return InventoryList(items=[])

    try:
        rows = query_all(
            """
            SELECT
                i.id::text AS id,
                i.pharmacy_id::text AS pharmacy_id,
                i.medicine_id::text AS medicine_id,
                m.generic_name AS name,
                COALESCE(m.strength, '') AS strength,
                i.status,
                COALESCE(i.price, 0)::int AS price,
                i.updated_at::text AS updated_at
            FROM public.inventory AS i
            JOIN public.medicines AS m ON m.id = i.medicine_id
            WHERE i.pharmacy_id = %s
            ORDER BY m.generic_name ASC, m.strength ASC NULLS LAST
            """,
            (pharmacy["id"],),
        )
    except PsycopgError as exc:
        raise _database_failure("listing inventory") from exc

    return InventoryList(items=[InventoryRow.model_validate(row) for row in rows])


@router.put("/{medicine_id}", response_model=InventoryRow)
def set_inventory(
    medicine_id: UUID,
    body: InventoryUpdate,
    user: CurrentUser = Depends(require_role("pharmacy")),
) -> InventoryRow:
    pharmacy = _pharmacy_for_user(user.id)
    _require_approved(pharmacy)
    if body.status != "out" and body.price == 0:
        raise AppError(
            "validation_error",
            "Price must be greater than zero unless the medicine is out of stock.",
            422,
        )

    try:
        medicine = query_one(
            "SELECT id FROM public.medicines WHERE id = %s",
            (str(medicine_id),),
        )
        if medicine is None:
            raise AppError("not_found", "Medicine not found.", 404)

        row = query_one(
            """
            WITH saved AS (
                INSERT INTO public.inventory (pharmacy_id, medicine_id, status, price, updated_at)
                VALUES (%s, %s, %s, %s, now())
                ON CONFLICT (pharmacy_id, medicine_id)
                DO UPDATE SET status = EXCLUDED.status,
                              price = EXCLUDED.price,
                              updated_at = now()
                RETURNING *
            )
            SELECT
                saved.id::text AS id,
                saved.pharmacy_id::text AS pharmacy_id,
                saved.medicine_id::text AS medicine_id,
                m.generic_name AS name,
                COALESCE(m.strength, '') AS strength,
                saved.status,
                COALESCE(saved.price, 0)::int AS price,
                saved.updated_at::text AS updated_at
            FROM saved
            JOIN public.medicines AS m ON m.id = saved.medicine_id
            """,
            (pharmacy["id"], str(medicine_id), body.status, body.price),
        )
    except AppError:
        raise
    except errors.ForeignKeyViolation as exc:
        raise AppError("not_found", "Medicine not found.", 404) from exc
    except PsycopgError as exc:
        raise _database_failure("updating inventory") from exc

    if row is None:
        raise AppError("internal_error", "The inventory item could not be saved.", 500)
    return InventoryRow.model_validate(row)


@router.post("/import", response_model=ImportResult)
async def import_inventory(
    file: UploadFile = File(...),
    user: CurrentUser = Depends(require_role("pharmacy")),
) -> ImportResult:
    pharmacy = _pharmacy_for_user(user.id)
    _require_approved(pharmacy)

    content_type = (file.content_type or "").split(";", maxsplit=1)[0].strip().lower()
    if content_type not in ALLOWED_CSV_TYPES:
        raise AppError("invalid_csv", "Upload a CSV file.", 400)

    content = await file.read(MAX_CSV_BYTES + 1)
    if len(content) > MAX_CSV_BYTES:
        raise AppError("invalid_csv", "CSV files must be 1 MB or smaller.", 400)

    csv_text = content.decode("utf-8", errors="replace")
    try:
        parsed_rows, row_errors = import_rows(csv_text)
    except InvalidCSV as exc:
        raise AppError("invalid_csv", str(exc), 400) from exc

    if parsed_rows:
        medicine_ids = [row.medicine_id for row in parsed_rows]
        statuses = [row.status for row in parsed_rows]
        prices = [row.price for row in parsed_rows]
        try:
            execute(
                """
                INSERT INTO public.inventory (pharmacy_id, medicine_id, status, price, updated_at)
                SELECT %s, incoming.medicine_id, incoming.status, incoming.price, now()
                FROM unnest(
                    %s::uuid[],
                    %s::text[],
                    %s::numeric[]
                ) AS incoming(medicine_id, status, price)
                ON CONFLICT (pharmacy_id, medicine_id)
                DO UPDATE SET status = EXCLUDED.status,
                              price = EXCLUDED.price,
                              updated_at = now()
                """,
                (pharmacy["id"], medicine_ids, statuses, prices),
            )
        except PsycopgError as exc:
            raise _database_failure("importing inventory") from exc

    return ImportResult(
        imported=len(parsed_rows),
        failed=[{"row": error.row, "reason": error.reason} for error in row_errors],
    )
