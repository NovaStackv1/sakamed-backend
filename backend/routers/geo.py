"""Authenticated geospatial utility endpoints (server-side geocoding proxy)."""

from fastapi import APIRouter, Depends, Query

from core.errors import AppError
from core.rate_limit import rate_limit
from core.security import CurrentUser, get_current_user
from schemas.geo import ReverseGeocodeResponse
from services.geocoding import reverse_geocode

router = APIRouter(prefix="/geo", tags=["geo"])


@router.get(
    "/reverse",
    response_model=ReverseGeocodeResponse,
    dependencies=[Depends(rate_limit("geo_reverse", max_requests=30, window_seconds=60))],
)
def reverse_geocode_point(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    _user: CurrentUser = Depends(get_current_user),
) -> ReverseGeocodeResponse:
    """Return a human-readable address suggestion for user-selected coordinates."""
    if abs(lat) < 1e-6 and abs(lng) < 1e-6:
        raise AppError("validation_error", "Provide valid non-zero coordinates.", 400)
    return reverse_geocode(lat=lat, lng=lng)
