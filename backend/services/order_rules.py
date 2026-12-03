"""Pure domain rules for delivery orders, state transitions, and stock freshness."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

ORDERABLE_STOCK_STATUSES: frozenset[str] = frozenset({"in_stock", "low"})

ALLOWED_ORDER_TRANSITIONS: dict[str, dict[str, str]] = {
    "requested": {
        "accepted": "pharmacy",
        "rejected": "pharmacy",
        "cancelled": "patient",
    },
    "accepted": {
        "out_for_delivery": "pharmacy",
    },
    "out_for_delivery": {
        "delivered": "pharmacy",
    },
    "delivered": {},
    "rejected": {},
    "cancelled": {},
}

VALID_ORDER_STATUSES: frozenset[str] = frozenset(ALLOWED_ORDER_TRANSITIONS.keys())


class OrderRuleError(Exception):
    """Domain validation error mapped to the standard API error envelope."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class PharmacySnapshot:
    """Minimal pharmacy state required to validate an incoming order."""

    id: UUID
    status: str
    offers_delivery: bool
    delivery_fee: float


@dataclass(frozen=True, slots=True)
class InventoryItemSnapshot:
    """Current pharmacy inventory state for a single medicine."""

    medicine_id: UUID
    medicine_name: str
    status: str
    price: float | None
    requires_prescription: bool


@dataclass(frozen=True, slots=True)
class RequestedOrderItem:
    """Normalized item quantity requested by a patient."""

    medicine_id: UUID
    quantity: int


@dataclass(frozen=True, slots=True)
class PricedOrderItem:
    """Validated order item with its price captured at order creation time."""

    medicine_id: UUID
    medicine_name: str
    quantity: int
    price_at_order: float


@dataclass(frozen=True, slots=True)
class ValidatedOrderPlan:
    """Result of validating an order before database persistence."""

    items: tuple[PricedOrderItem, ...]
    items_subtotal: float
    delivery_fee: float
    total_amount: float
    requires_prescription: bool


def validate_status_transition(current_status: str, target_status: str, actor_role: str) -> str:
    """Validate an order status change against the allowed state machine and caller role."""
    if current_status not in VALID_ORDER_STATUSES:
        raise OrderRuleError(
            400,
            "invalid_status_transition",
            f"Unknown current order status '{current_status}'.",
        )
    if target_status not in VALID_ORDER_STATUSES:
        raise OrderRuleError(
            400,
            "invalid_status_transition",
            f"Unknown target order status '{target_status}'.",
        )

    allowed_targets = ALLOWED_ORDER_TRANSITIONS[current_status]
    required_role = allowed_targets.get(target_status)
    if required_role is None:
        raise OrderRuleError(
            400,
            "invalid_status_transition",
            f"Cannot transition order from '{current_status}' to '{target_status}'.",
        )
    if actor_role != required_role:
        raise OrderRuleError(
            400,
            "invalid_status_transition",
            f"Role '{actor_role}' cannot move order from '{current_status}' to '{target_status}'.",
        )

    return target_status


def validate_order_creation(
    pharmacy: PharmacySnapshot,
    requested_items: Sequence[RequestedOrderItem],
    inventory_by_medicine: Mapping[UUID, InventoryItemSnapshot],
    prescription_url: str | None,
) -> ValidatedOrderPlan:
    """Validate pharmacy eligibility, item stock, prescription rule, and price totals."""
    if pharmacy.status != "approved":
        raise OrderRuleError(
            400,
            "pharmacy_not_approved",
            "Orders can only be placed with approved pharmacies.",
        )
    if not pharmacy.offers_delivery:
        raise OrderRuleError(
            400,
            "delivery_not_offered",
            "This pharmacy does not offer delivery.",
        )
    if pharmacy.delivery_fee < 0:
        raise OrderRuleError(
            400,
            "validation_error",
            "Pharmacy delivery fee cannot be negative.",
        )
    if not requested_items:
        raise OrderRuleError(
            400,
            "validation_error",
            "An order must include at least one medicine.",
        )

    priced_items: list[PricedOrderItem] = []
    seen_medicines: set[UUID] = set()
    requires_prescription = False
    subtotal = 0.0

    for req_item in requested_items:
        if req_item.quantity < 1:
            raise OrderRuleError(
                400,
                "validation_error",
                "Item quantity must be at least 1.",
            )
        if req_item.medicine_id in seen_medicines:
            raise OrderRuleError(
                400,
                "validation_error",
                f"Duplicate medicine '{req_item.medicine_id}' in order request.",
            )
        seen_medicines.add(req_item.medicine_id)

        stock_item = inventory_by_medicine.get(req_item.medicine_id)
        if stock_item is None:
            raise OrderRuleError(
                400,
                "validation_error",
                f"Medicine '{req_item.medicine_id}' is not listed by this pharmacy.",
            )
        if stock_item.status not in ORDERABLE_STOCK_STATUSES:
            raise OrderRuleError(
                400,
                "validation_error",
                f"Medicine '{stock_item.medicine_name}' is currently out of stock.",
            )
        if stock_item.price is None or stock_item.price < 0:
            raise OrderRuleError(
                400,
                "validation_error",
                f"Invalid price configured for '{stock_item.medicine_name}'.",
            )

        if stock_item.requires_prescription:
            requires_prescription = True

        priced_items.append(
            PricedOrderItem(
                medicine_id=stock_item.medicine_id,
                medicine_name=stock_item.medicine_name,
                quantity=req_item.quantity,
                price_at_order=stock_item.price,
            )
        )
        subtotal += stock_item.price * req_item.quantity

    has_prescription = bool(prescription_url and prescription_url.strip())
    if requires_prescription and not has_prescription:
        raise OrderRuleError(
            400,
            "prescription_required",
            "A prescription image is required for prescription-only medicines.",
        )

    items_subtotal = round(subtotal, 2)
    delivery_fee = round(pharmacy.delivery_fee, 2)
    total_amount = round(items_subtotal + delivery_fee, 2)

    return ValidatedOrderPlan(
        items=tuple(priced_items),
        items_subtotal=items_subtotal,
        delivery_fee=delivery_fee,
        total_amount=total_amount,
        requires_prescription=requires_prescription,
    )


def is_stock_stale(
    updated_at: datetime,
    *,
    stale_after_hours: int = 48,
    now: datetime | None = None,
) -> bool:
    """Return True when a stock entry is older than the configured freshness window."""
    reference_now = _ensure_utc(now) if now is not None else datetime.now(UTC)
    updated_utc = _ensure_utc(updated_at)
    return (reference_now - updated_utc) > timedelta(hours=stale_after_hours)


def can_access_order(
    user_id: UUID,
    user_role: str,
    patient_id: UUID,
    pharmacy_owner_id: UUID,
) -> bool:
    """Enforce order visibility: owning patient or receiving pharmacy owner only."""
    if user_role == "patient":
        return user_id == patient_id
    if user_role == "pharmacy":
        return user_id == pharmacy_owner_id
    return False


def format_medicine_name(generic_name: str, strength: str | None) -> str:
    """Format a medicine's display name from its generic name and optional strength."""
    if strength:
        return f"{generic_name} {strength}"
    return generic_name


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes as UTC or convert aware datetimes to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)
