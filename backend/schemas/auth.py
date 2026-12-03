import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9 ]{6,18}$")


class MeResponse(BaseModel):
    id: UUID
    role: Literal["patient", "pharmacy", "admin"]
    full_name: str | None
    phone: str | None
    default_delivery_address: str | None
    consent_accepted: bool
    pharmacy_status: Literal["pending", "approved", "rejected"] | None
    rejection_reason: str | None


class MeUpdate(BaseModel):
    # extra="forbid": sending "role" (or any unknown field) is rejected with 422
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = None
    default_delivery_address: str | None = Field(default=None, max_length=300)
    consent_accepted: Literal[True] | None = None

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not PHONE_PATTERN.match(value):
            raise ValueError("Enter a valid phone number, for example +254700000000")
        return value
