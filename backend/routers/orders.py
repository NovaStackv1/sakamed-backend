"""Delivery order creation, listing, detail view, and status transition endpoints."""

from collections import defaultdict
from typing import NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from core.db import get_pool, query_all, query_one
from core.errors import AppError
from core.security import CurrentUser, require_role
from schemas.orders import (
    OrderCreateRequest,
    OrderItemResponse,
    OrderListResponse,
    OrderResponse,
    OrderStatus,
    OrderStatusUpdateRequest,
)
from services.order_rules import (
    InventoryItemSnapshot,
    OrderRuleError,
    PharmacySnapshot,
    RequestedOrderItem,
    can_access_order,
    format_medicine_name,
    validate_order_creation,
    validate_status_transition,
)
from services.storage import create_signed_url

router = APIRouter(tags=["orders"])

PHARMACY_FOR_ORDER_QUERY = """
    SELECT id, status, offers_delivery, delivery_fee
    FROM public.pharmacies
    WHERE id = %s
"""

INVENTORY_FOR_ORDER_QUERY = """
    SELECT
        i.medicine_id,
        m.generic_name,
        m.strength,
        m.requires_prescription,
        i.status,
        i.price
    FROM public.inventory i
    JOIN public.medicines m ON m.id = i.medicine_id
    WHERE i.pharmacy_id = %s
      AND i.medicine_id = ANY(%s::uuid[])
"""

ORDER_BASE_SELECT = """
    SELECT
        o.id,
        o.patient_id,
        o.pharmacy_id,
        ph.name AS pharmacy_name,
        ph.owner_id AS pharmacy_owner_id,
        o.delivery_fee,
        o.status,
        o.delivery_address,
        ST_Y(o.delivery_location::geometry) AS delivery_lat,
        ST_X(o.delivery_location::geometry) AS delivery_lng,
        ST_Y(ph.location::geometry) AS pharmacy_lat,
        ST_X(ph.location::geometry) AS pharmacy_lng,
        o.patient_phone,
        o.prescription_image_url,
        o.notes,
        o.created_at
    FROM public.orders o
    JOIN public.pharmacies ph ON ph.id = o.pharmacy_id
"""

ORDER_ITEMS_QUERY = """
    SELECT
        oi.id,
        oi.order_id,
        oi.medicine_id,
        m.generic_name,
        m.strength,
        oi.quantity,
        oi.price_at_order
    FROM public.order_items oi
    JOIN public.medicines m ON m.id = oi.medicine_id
    WHERE oi.order_id = ANY(%s::uuid[])
    ORDER BY m.generic_name ASC
"""


def _raise_rule_error(err: OrderRuleError) -> NoReturn:
    raise AppError(err.code, err.message, err.status_code) from err


def _resolve_prescription_url(stored_path: str | None) -> str | None:
    if not stored_path:
        return None
    if stored_path.startswith(("http://", "https://")):
        return stored_path
    return create_signed_url(stored_path)


def _load_items_grouped(order_ids: list[str], conn=None) -> dict[UUID, list[OrderItemResponse]]:
    if not order_ids:
        return {}

    if conn is not None:
        rows = conn.execute(ORDER_ITEMS_QUERY, (order_ids,)).fetchall()
    else:
        rows = query_all(ORDER_ITEMS_QUERY, (order_ids,))

    grouped: dict[UUID, list[OrderItemResponse]] = defaultdict(list)
    for row in rows:
        order_id = UUID(str(row["order_id"]))
        grouped[order_id].append(
            OrderItemResponse(
                id=UUID(str(row["id"])),
                medicine_id=UUID(str(row["medicine_id"])),
                medicine_name=format_medicine_name(row["generic_name"], row["strength"]),
                quantity=int(row["quantity"]),
                price_at_order=float(row["price_at_order"]),
            )
        )
    return grouped


def _build_order_response(
    order_row: dict,
    items: list[OrderItemResponse],
) -> OrderResponse:
    delivery_fee = float(order_row["delivery_fee"])
    items_subtotal = sum(item.price_at_order * item.quantity for item in items)
    total_amount = round(items_subtotal + delivery_fee, 2)

    delivery_lat = order_row.get("delivery_lat")
    delivery_lng = order_row.get("delivery_lng")
    pharmacy_lat = order_row.get("pharmacy_lat")
    pharmacy_lng = order_row.get("pharmacy_lng")

    return OrderResponse(
        id=UUID(str(order_row["id"])),
        patient_id=UUID(str(order_row["patient_id"])),
        pharmacy_id=UUID(str(order_row["pharmacy_id"])),
        pharmacy_name=order_row["pharmacy_name"],
        status=order_row["status"],
        delivery_address=order_row["delivery_address"],
        delivery_lat=float(delivery_lat) if delivery_lat is not None else None,
        delivery_lng=float(delivery_lng) if delivery_lng is not None else None,
        pharmacy_lat=float(pharmacy_lat) if pharmacy_lat is not None else None,
        pharmacy_lng=float(pharmacy_lng) if pharmacy_lng is not None else None,
        patient_phone=order_row["patient_phone"],
        prescription_image_url=_resolve_prescription_url(order_row["prescription_image_url"]),
        notes=order_row["notes"],
        items=items,
        delivery_fee=delivery_fee,
        total_amount=total_amount,
        created_at=order_row["created_at"],
    )


def _fetch_authorized_order(order_id: UUID, user: CurrentUser) -> dict:
    row = query_one(f"{ORDER_BASE_SELECT} WHERE o.id = %s", (str(order_id),))
    if row is None:
        raise AppError("not_found", "Order not found", 404)

    allowed = can_access_order(
        UUID(user.id),
        user.role,
        UUID(str(row["patient_id"])),
        UUID(str(row["pharmacy_owner_id"])),
    )
    if not allowed:
        raise AppError("not_found", "Order not found", 404)

    return row


@router.post("/orders", response_model=OrderResponse, status_code=201)
def create_order(
    payload: OrderCreateRequest,
    user: CurrentUser = Depends(require_role("patient")),
) -> OrderResponse:
    """Create a pay-on-delivery order after validating pharmacy, stock, and prescription rules."""
    if (payload.delivery_lat is None) != (payload.delivery_lng is None):
        raise AppError(
            "validation_error",
            "Provide both delivery_lat and delivery_lng, or omit both.",
            400,
        )

    requested_items = [
        RequestedOrderItem(medicine_id=item.medicine_id, quantity=item.quantity)
        for item in payload.items
    ]
    medicine_ids = [str(item.medicine_id) for item in payload.items]

    with get_pool().connection() as conn:
        pharmacy_row = conn.execute(
            PHARMACY_FOR_ORDER_QUERY,
            (str(payload.pharmacy_id),),
        ).fetchone()
        if pharmacy_row is None:
            raise AppError("not_found", "Pharmacy not found", 404)

        inventory_rows = conn.execute(
            INVENTORY_FOR_ORDER_QUERY,
            (str(payload.pharmacy_id), medicine_ids),
        ).fetchall()

        pharmacy = PharmacySnapshot(
            id=UUID(str(pharmacy_row["id"])),
            status=pharmacy_row["status"],
            offers_delivery=bool(pharmacy_row["offers_delivery"]),
            delivery_fee=float(pharmacy_row["delivery_fee"]),
        )
        inventory_by_medicine = {
            UUID(str(row["medicine_id"])): InventoryItemSnapshot(
                medicine_id=UUID(str(row["medicine_id"])),
                medicine_name=format_medicine_name(row["generic_name"], row["strength"]),
                status=row["status"],
                price=float(row["price"]) if row["price"] is not None else None,
                requires_prescription=bool(row["requires_prescription"]),
            )
            for row in inventory_rows
        }

        try:
            plan = validate_order_creation(
                pharmacy=pharmacy,
                requested_items=requested_items,
                inventory_by_medicine=inventory_by_medicine,
                prescription_url=payload.prescription_url,
            )
        except OrderRuleError as err:
            _raise_rule_error(err)

        order_row = conn.execute(
            """
            INSERT INTO public.orders (
                patient_id,
                pharmacy_id,
                status,
                delivery_address,
                delivery_location,
                patient_phone,
                prescription_image_url,
                notes,
                delivery_fee
            )
            VALUES (
                %s,
                %s,
                'requested',
                %s,
                CASE
                    WHEN %s::double precision IS NOT NULL AND %s::double precision IS NOT NULL
                    THEN ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
                    ELSE NULL
                END,
                %s,
                %s,
                %s,
                %s
            )
            RETURNING id
            """,
            (
                user.id,
                str(payload.pharmacy_id),
                payload.delivery_address,
                payload.delivery_lng,
                payload.delivery_lat,
                payload.delivery_lng,
                payload.delivery_lat,
                payload.patient_phone,
                payload.prescription_url,
                payload.notes,
                plan.delivery_fee,
            ),
        ).fetchone()

        order_id = str(order_row["id"])
        for priced_item in plan.items:
            conn.execute(
                """
                INSERT INTO public.order_items (order_id, medicine_id, quantity, price_at_order)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    order_id,
                    str(priced_item.medicine_id),
                    priced_item.quantity,
                    priced_item.price_at_order,
                ),
            )

        created_order = conn.execute(
            f"{ORDER_BASE_SELECT} WHERE o.id = %s",
            (order_id,),
        ).fetchone()
        items_by_order = _load_items_grouped([order_id], conn=conn)

    return _build_order_response(created_order, items_by_order.get(UUID(order_id), []))


@router.get("/orders", response_model=OrderListResponse)
def list_orders(
    status: OrderStatus | None = Query(default=None),
    user: CurrentUser = Depends(require_role("patient", "pharmacy")),
) -> OrderListResponse:
    """List orders scoped to the authenticated patient or receiving pharmacy."""
    conditions = []
    params: list[str] = []

    if user.role == "patient":
        conditions.append("o.patient_id = %s")
        params.append(user.id)
    else:
        conditions.append("ph.owner_id = %s")
        params.append(user.id)

    if status is not None:
        conditions.append("o.status = %s")
        params.append(status)

    where_clause = " AND ".join(conditions)
    order_rows = query_all(
        f"{ORDER_BASE_SELECT} WHERE {where_clause} ORDER BY o.created_at DESC",
        tuple(params),
    )

    order_ids = [str(row["id"]) for row in order_rows]
    items_by_order = _load_items_grouped(order_ids)
    orders = [
        _build_order_response(row, items_by_order.get(UUID(str(row["id"])), []))
        for row in order_rows
    ]
    return OrderListResponse(orders=orders)


@router.get("/orders/{order_id}", response_model=OrderResponse)
def get_order_detail(
    order_id: UUID,
    user: CurrentUser = Depends(require_role("patient", "pharmacy")),
) -> OrderResponse:
    """Fetch a single order if owned by the patient or addressed to the pharmacy."""
    order_row = _fetch_authorized_order(order_id, user)
    items_by_order = _load_items_grouped([str(order_id)])
    return _build_order_response(order_row, items_by_order.get(order_id, []))


@router.patch("/orders/{order_id}/status", response_model=OrderResponse)
def update_order_status(
    order_id: UUID,
    payload: OrderStatusUpdateRequest,
    user: CurrentUser = Depends(require_role("patient", "pharmacy")),
) -> OrderResponse:
    """Advance or cancel an order according to the role-enforced state machine."""
    with get_pool().connection() as conn:
        order_row = conn.execute(
            f"{ORDER_BASE_SELECT} WHERE o.id = %s FOR UPDATE OF o",
            (str(order_id),),
        ).fetchone()
        if order_row is None or not can_access_order(
            UUID(user.id),
            user.role,
            UUID(str(order_row["patient_id"])),
            UUID(str(order_row["pharmacy_owner_id"])),
        ):
            raise AppError("not_found", "Order not found", 404)

        try:
            next_status = validate_status_transition(order_row["status"], payload.status, user.role)
        except OrderRuleError as err:
            _raise_rule_error(err)

        conn.execute(
            "UPDATE public.orders SET status = %s WHERE id = %s",
            (next_status, str(order_id)),
        )
        updated_row = conn.execute(
            f"{ORDER_BASE_SELECT} WHERE o.id = %s",
            (str(order_id),),
        ).fetchone()
        items_by_order = _load_items_grouped([str(order_id)], conn=conn)

    return _build_order_response(updated_row, items_by_order.get(order_id, []))
