"""Pydantic schemas for server-side geocoding helpers."""

from typing import Literal

from pydantic import BaseModel

GeocodeStatus = Literal["ok", "no_results", "unconfigured", "unavailable"]


class ReverseGeocodeResponse(BaseModel):
    lat: float
    lng: float
    formatted_address: str | None = None
    plus_code: str | None = None
    place_id: str | None = None
    status: GeocodeStatus = "ok"
