"""Unit tests for Backend 3 order validation, state machine, and stock freshness rules."""

from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from services.order_rules import (
    InventoryItemSnapshot,
    OrderRuleError,
    PharmacySnapshot,
    RequestedOrderItem,
    can_access_order,
    is_stock_stale,
    validate_order_creation,
    validate_status_transition,
)


def _approved_pharmacy(
    *, offers_delivery: bool = True, delivery_fee: float = 100.0
) -> PharmacySnapshot:
    return PharmacySnapshot(
        id=uuid4(),
        status="approved",
        offers_delivery=offers_delivery,
        delivery_fee=delivery_fee,
    )


def _stock_item(
    *,
    name: str = "Paracetamol 500mg",
    status: str = "in_stock",
    price: float = 50.0,
    requires_prescription: bool = False,
) -> InventoryItemSnapshot:
    return InventoryItemSnapshot(
        medicine_id=uuid4(),
        medicine_name=name,
        status=status,
        price=price,
        requires_prescription=requires_prescription,
    )


@pytest.mark.parametrize(
    ("current_status", "target_status", "actor_role"),
    [
        ("requested", "accepted", "pharmacy"),
        ("requested", "rejected", "pharmacy"),
        ("requested", "cancelled", "patient"),
        ("accepted", "out_for_delivery", "pharmacy"),
        ("out_for_delivery", "delivered", "pharmacy"),
    ],
)
def test_allowed_status_transitions_succeed(
    current_status: str, target_status: str, actor_role: str
) -> None:
    result = validate_status_transition(current_status, target_status, actor_role)
    assert result == target_status


@pytest.mark.parametrize(
    ("current_status", "target_status", "actor_role"),
    [
        ("requested", "out_for_delivery", "pharmacy"),
        ("requested", "delivered", "pharmacy"),
        ("accepted", "rejected", "pharmacy"),
        ("accepted", "cancelled", "patient"),
        ("accepted", "delivered", "pharmacy"),
        ("out_for_delivery", "cancelled", "patient"),
        ("delivered", "accepted", "pharmacy"),
        ("rejected", "accepted", "pharmacy"),
        ("cancelled", "requested", "patient"),
        ("requested", "accepted", "patient"),
        ("requested", "rejected", "patient"),
        ("requested", "cancelled", "pharmacy"),
        ("accepted", "out_for_delivery", "patient"),
        ("requested", "unknown_status", "pharmacy"),
        ("unknown_status", "accepted", "pharmacy"),
    ],
)
def test_disallowed_status_transitions_fail(
    current_status: str, target_status: str, actor_role: str
) -> None:
    with pytest.raises(OrderRuleError) as exc_info:
        validate_status_transition(current_status, target_status, actor_role)

    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "invalid_status_transition"


def test_create_order_captures_prices_and_computes_total() -> None:
    pharmacy = _approved_pharmacy(delivery_fee=120.0)
    paracetamol = _stock_item(name="Paracetamol 500mg", status="in_stock", price=50.0)
    ors = _stock_item(name="ORS Sachet", status="low", price=35.5)

    plan = validate_order_creation(
        pharmacy=pharmacy,
        requested_items=[
            RequestedOrderItem(medicine_id=paracetamol.medicine_id, quantity=2),
            RequestedOrderItem(medicine_id=ors.medicine_id, quantity=3),
        ],
        inventory_by_medicine={
            paracetamol.medicine_id: paracetamol,
            ors.medicine_id: ors,
        },
        prescription_url=None,
    )

    assert plan.requires_prescription is False
    assert plan.items_subtotal == 206.5
    assert plan.delivery_fee == 120.0
    assert plan.total_amount == 326.5
    assert [(item.medicine_id, item.price_at_order, item.quantity) for item in plan.items] == [
        (paracetamol.medicine_id, 50.0, 2),
        (ors.medicine_id, 35.5, 3),
    ]


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_create_order_rejects_unapproved_pharmacy(status: str) -> None:
    pharmacy = PharmacySnapshot(
        id=uuid4(),
        status=status,
        offers_delivery=True,
        delivery_fee=100.0,
    )
    item = _stock_item()

    with pytest.raises(OrderRuleError) as exc_info:
        validate_order_creation(
            pharmacy=pharmacy,
            requested_items=[RequestedOrderItem(medicine_id=item.medicine_id, quantity=1)],
            inventory_by_medicine={item.medicine_id: item},
            prescription_url=None,
        )

    assert exc_info.value.code == "pharmacy_not_approved"


def test_create_order_rejects_pharmacy_without_delivery() -> None:
    pharmacy = _approved_pharmacy(offers_delivery=False, delivery_fee=0.0)
    item = _stock_item()

    with pytest.raises(OrderRuleError) as exc_info:
        validate_order_creation(
            pharmacy=pharmacy,
            requested_items=[RequestedOrderItem(medicine_id=item.medicine_id, quantity=1)],
            inventory_by_medicine={item.medicine_id: item},
            prescription_url=None,
        )

    assert exc_info.value.code == "delivery_not_offered"


@pytest.mark.parametrize("rx_url", [None, "", "   "])
def test_create_order_requires_prescription_for_rx_items(rx_url: str | None) -> None:
    pharmacy = _approved_pharmacy()
    amox = _stock_item(name="Amoxicillin 500mg", price=350.0, requires_prescription=True)

    with pytest.raises(OrderRuleError) as exc_info:
        validate_order_creation(
            pharmacy=pharmacy,
            requested_items=[RequestedOrderItem(medicine_id=amox.medicine_id, quantity=1)],
            inventory_by_medicine={amox.medicine_id: amox},
            prescription_url=rx_url,
        )

    assert exc_info.value.code == "prescription_required"


def test_create_order_allows_rx_item_when_prescription_provided() -> None:
    pharmacy = _approved_pharmacy(delivery_fee=100.0)
    amox = _stock_item(name="Amoxicillin 500mg", price=350.0, requires_prescription=True)

    plan = validate_order_creation(
        pharmacy=pharmacy,
        requested_items=[RequestedOrderItem(medicine_id=amox.medicine_id, quantity=1)],
        inventory_by_medicine={amox.medicine_id: amox},
        prescription_url="prescriptions/patient-1/rx-01.jpg",
    )

    assert plan.requires_prescription is True
    assert plan.total_amount == 450.0


def test_create_order_rejects_out_of_stock_or_missing_or_duplicate_items() -> None:
    pharmacy = _approved_pharmacy()
    out_item = _stock_item(status="out")
    in_item = _stock_item(status="in_stock")

    with pytest.raises(OrderRuleError) as exc_out:
        validate_order_creation(
            pharmacy=pharmacy,
            requested_items=[RequestedOrderItem(medicine_id=out_item.medicine_id, quantity=1)],
            inventory_by_medicine={out_item.medicine_id: out_item},
            prescription_url=None,
        )
    assert exc_out.value.code == "validation_error"

    with pytest.raises(OrderRuleError) as exc_missing:
        validate_order_creation(
            pharmacy=pharmacy,
            requested_items=[RequestedOrderItem(medicine_id=uuid4(), quantity=1)],
            inventory_by_medicine={in_item.medicine_id: in_item},
            prescription_url=None,
        )
    assert exc_missing.value.code == "validation_error"

    with pytest.raises(OrderRuleError) as exc_dup:
        validate_order_creation(
            pharmacy=pharmacy,
            requested_items=[
                RequestedOrderItem(medicine_id=in_item.medicine_id, quantity=1),
                RequestedOrderItem(medicine_id=in_item.medicine_id, quantity=2),
            ],
            inventory_by_medicine={in_item.medicine_id: in_item},
            prescription_url=None,
        )
    assert exc_dup.value.code == "validation_error"


def test_create_order_rejects_empty_items_or_non_positive_quantity() -> None:
    pharmacy = _approved_pharmacy()
    item = _stock_item()

    with pytest.raises(OrderRuleError) as exc_empty:
        validate_order_creation(
            pharmacy=pharmacy,
            requested_items=[],
            inventory_by_medicine={item.medicine_id: item},
            prescription_url=None,
        )
    assert exc_empty.value.code == "validation_error"

    with pytest.raises(OrderRuleError) as exc_qty:
        validate_order_creation(
            pharmacy=pharmacy,
            requested_items=[RequestedOrderItem(medicine_id=item.medicine_id, quantity=0)],
            inventory_by_medicine={item.medicine_id: item},
            prescription_url=None,
        )
    assert exc_qty.value.code == "validation_error"


def test_is_stock_stale_respects_threshold_and_timezones() -> None:
    now = datetime(2026, 12, 3, 12, 0, 0, tzinfo=UTC)

    assert is_stock_stale(now - timedelta(hours=47, minutes=59), now=now) is False
    assert is_stock_stale(now - timedelta(hours=48), now=now) is False
    assert is_stock_stale(now - timedelta(hours=48, seconds=1), now=now) is True

    eat = timezone(timedelta(hours=3))
    fresh_eat = (now - timedelta(hours=10)).astimezone(eat)
    stale_naive = (now - timedelta(hours=50)).replace(tzinfo=None)
    assert is_stock_stale(fresh_eat, now=now) is False
    assert is_stock_stale(stale_naive, now=now) is True


def test_can_access_order_enforces_patient_and_pharmacy_isolation() -> None:
    patient_id = uuid4()
    other_patient_id = uuid4()
    pharmacy_owner_id = uuid4()
    other_pharmacy_owner_id = uuid4()

    assert can_access_order(patient_id, "patient", patient_id, pharmacy_owner_id) is True
    assert can_access_order(other_patient_id, "patient", patient_id, pharmacy_owner_id) is False
    assert can_access_order(pharmacy_owner_id, "pharmacy", patient_id, pharmacy_owner_id) is True
    assert (
        can_access_order(other_pharmacy_owner_id, "pharmacy", patient_id, pharmacy_owner_id)
        is False
    )
    assert can_access_order(patient_id, "admin", patient_id, pharmacy_owner_id) is False
