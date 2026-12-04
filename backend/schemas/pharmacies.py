from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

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

    @model_validator(mode="after")
    def reject_null_island(self) -> "PharmacyCreate":
        if abs(self.lat) < 1e-6 and abs(self.lng) < 1e-6:
            raise ValueError("Please pick a valid pharmacy location on the map.")
        return self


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

    @model_validator(mode="after")
    def reject_null_island(self) -> "PharmacyUpdate":
        if (
            self.lat is not None
            and self.lng is not None
            and abs(self.lat) < 1e-6
            and abs(self.lng) < 1e-6
        ):
            raise ValueError("Please pick a valid pharmacy location on the map.")
        return self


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
