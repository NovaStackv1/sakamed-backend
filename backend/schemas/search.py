"""Pydantic request and response schemas for nearby pharmacy search and detail views."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

StockStatus = Literal["in_stock", "low", "out"]


class NearbyStockItem(BaseModel):
    """Availability snapshot for a single medicine at a nearby pharmacy."""

    medicine_id: UUID
    name: str
    status: StockStatus
    price: float | None = Field(default=None, ge=0)
    updated_at: datetime
    is_stale: bool = False


class NearbyPharmacyResult(BaseModel):
    """Approved nearby pharmacy entry sorted by distance."""

    id: UUID
    name: str
    distance_km: float = Field(ge=0)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    phone: str
    offers_delivery: bool
    delivery_fee: float = Field(ge=0)
    items: list[NearbyStockItem]


class NearbySearchResponse(BaseModel):
    """Response payload for GET /api/v1/pharmacies/nearby."""

    pharmacies: list[NearbyPharmacyResult]


class PharmacyDetailStockItem(BaseModel):
    """Medicine stock entry displayed on a pharmacy's detail page."""

    medicine_id: UUID
    name: str
    strength: str | None = None
    form: str | None = None
    requires_prescription: bool = False
    status: StockStatus
    price: float | None = Field(default=None, ge=0)
    updated_at: datetime
    is_stale: bool = False


class PharmacyDetailResponse(BaseModel):
    """Response payload for GET /api/v1/pharmacies/{id}."""

    id: UUID
    name: str
    address: str
    phone: str
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    opening_hours: str | None = None
    offers_delivery: bool
    delivery_fee: float = Field(ge=0)
    items: list[PharmacyDetailStockItem]
