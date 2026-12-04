"""Pydantic request and response schemas for delivery orders."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

OrderStatus = Literal[
    "requested",
    "accepted",
    "out_for_delivery",
    "delivered",
    "rejected",
    "cancelled",
]


class OrderItemCreate(BaseModel):
    """Single medicine line item requested in an order."""

    medicine_id: UUID
    quantity: int = Field(ge=1, le=1000)


class OrderCreateRequest(BaseModel):
    """Request body for POST /api/v1/orders."""

    pharmacy_id: UUID
    items: list[OrderItemCreate] = Field(min_length=1)
    delivery_address: str = Field(min_length=3, max_length=500)
    delivery_lat: float | None = Field(default=None, ge=-90, le=90)
    delivery_lng: float | None = Field(default=None, ge=-180, le=180)
    patient_phone: str = Field(min_length=7, max_length=20)
    prescription_url: str | None = None
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def reject_null_island(self) -> "OrderCreateRequest":
        if (
            self.delivery_lat is not None
            and self.delivery_lng is not None
            and abs(self.delivery_lat) < 1e-6
            and abs(self.delivery_lng) < 1e-6
        ):
            raise ValueError("Delivery coordinates cannot be (0, 0).")
        return self


class OrderStatusUpdateRequest(BaseModel):
    """Request body for PATCH /api/v1/orders/{id}/status."""

    status: OrderStatus
    reason: str | None = Field(default=None, max_length=500)


class OrderItemResponse(BaseModel):
    """Persisted order item with captured unit price at order time."""

    id: UUID
    medicine_id: UUID
    medicine_name: str
    quantity: int = Field(ge=1)
    price_at_order: float = Field(ge=0)


class OrderResponse(BaseModel):
    """Full delivery order view returned to owning patient or receiving pharmacy."""

    id: UUID
    patient_id: UUID
    pharmacy_id: UUID
    pharmacy_name: str | None = None
    status: OrderStatus
    delivery_address: str
    delivery_lat: float | None = None
    delivery_lng: float | None = None
    pharmacy_lat: float | None = None
    pharmacy_lng: float | None = None
    patient_phone: str
    prescription_image_url: str | None = None
    notes: str | None = None
    items: list[OrderItemResponse]
    delivery_fee: float = Field(ge=0)
    total_amount: float = Field(ge=0)
    created_at: datetime


class OrderListResponse(BaseModel):
    """Response payload for GET /api/v1/orders."""

    orders: list[OrderResponse]
