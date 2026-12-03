from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PharmacyStatus = Literal["pending", "approved", "rejected"]


class PharmacyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    ppb_license_no: str = Field(min_length=3, max_length=60)
    phone: str = Field(pattern=r"^\+?[0-9 ]{7,20}$")
    address: str = Field(min_length=3, max_length=200)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    opening_hours: str = Field(min_length=1, max_length=120)
    offers_delivery: bool
    delivery_fee: int = Field(ge=0)


class PharmacyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    phone: str | None = None
    address: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    opening_hours: str | None = None
    offers_delivery: bool | None = None
    delivery_fee: int | None = Field(default=None, ge=0)


class PharmacyAdminAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "reject"]
    reason: str | None = None


class PharmacyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    owner_id: str
    name: str
    ppb_license_no: str
    phone: str
    address: str
    lat: float
    lng: float
    opening_hours: str
    status: PharmacyStatus
    rejection_reason: str | None
    offers_delivery: bool
    delivery_fee: int
    created_at: str


class PharmacyList(BaseModel):
    pharmacies: list[PharmacyOut]
