"""Server-side Google Maps Platform Geocoding REST proxy.

Proxies reverse geocoding on the backend to avoid browser CORS restrictions,
keep the server API key private, and degrade gracefully when unconfigured.
Docs: https://developers.google.com/maps/documentation/geocoding/overview?utm_campaign=gmp_git_agentskills_v1
"""

import logging

import httpx

from core.config import settings
from schemas.geo import ReverseGeocodeResponse

logger = logging.getLogger("sakamed.geocoding")

GEOCODE_V4_URL = "https://geocode.googleapis.com/v4/geocode/location"
GEOCODE_REST_URL = "https://maps.googleapis.com/maps/api/geocode/json"
GMP_ATTRIBUTION_HEADER = "gmp_git_agentskills_v1"


def _parse_v4_response(lat: float, lng: float, data: dict) -> ReverseGeocodeResponse:
    results = data.get("results") or []
    plus_code_obj = data.get("plusCode") or {}
    plus_code = plus_code_obj.get("compoundCode") or plus_code_obj.get("globalCode")
    if not results:
        return ReverseGeocodeResponse(
            lat=lat,
            lng=lng,
            plus_code=plus_code,
            status="no_results",
        )
    top = results[0]
    return ReverseGeocodeResponse(
        lat=lat,
        lng=lng,
        formatted_address=top.get("formattedAddress"),
        plus_code=plus_code,
        place_id=top.get("placeId"),
        status="ok",
    )


def _parse_classic_response(lat: float, lng: float, data: dict) -> ReverseGeocodeResponse:
    status = data.get("status")
    plus_code_obj = data.get("plus_code") or {}
    plus_code = plus_code_obj.get("compound_code") or plus_code_obj.get("global_code")
    if status == "ZERO_RESULTS":
        return ReverseGeocodeResponse(
            lat=lat,
            lng=lng,
            plus_code=plus_code,
            status="no_results",
        )
    if status != "OK":
        logger.warning("Geocoding REST API returned status=%s", status)
        return ReverseGeocodeResponse(lat=lat, lng=lng, status="unavailable")

    results = data.get("results") or []
    if not results:
        return ReverseGeocodeResponse(
            lat=lat,
            lng=lng,
            plus_code=plus_code,
            status="no_results",
        )
    top = results[0]
    return ReverseGeocodeResponse(
        lat=lat,
        lng=lng,
        formatted_address=top.get("formatted_address"),
        plus_code=plus_code,
        place_id=top.get("place_id"),
        status="ok",
    )


def reverse_geocode(lat: float, lng: float) -> ReverseGeocodeResponse:
    """Resolve coordinates into a human-readable address suggestion for user review."""
    api_key = settings.google_maps_api_key.strip()
    if not api_key:
        return ReverseGeocodeResponse(lat=lat, lng=lng, status="unconfigured")

    timeout = float(settings.maps_timeout_seconds)
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "results.placeId,results.formattedAddress,plusCode",
        "X-Goog-Maps-Solution-ID": GMP_ATTRIBUTION_HEADER,
    }
    params = {
        "location.latitude": f"{lat:.6f}",
        "location.longitude": f"{lng:.6f}",
        "languageCode": "en",
        "regionCode": "KE",
    }

    try:
        resp = httpx.get(GEOCODE_V4_URL, params=params, headers=headers, timeout=timeout)
        if resp.status_code == 200:
            return _parse_v4_response(lat, lng, resp.json())

        # Fall back to the standard Geocoding REST endpoint if v4 is unavailable on this key.
        if resp.status_code in (403, 404):
            classic = httpx.get(
                GEOCODE_REST_URL,
                params={
                    "latlng": f"{lat:.6f},{lng:.6f}",
                    "language": "en",
                    "region": "ke",
                    "key": api_key,
                },
                headers={"X-Goog-Maps-Solution-ID": GMP_ATTRIBUTION_HEADER},
                timeout=timeout,
            )
            if classic.status_code == 200:
                return _parse_classic_response(lat, lng, classic.json())

        logger.warning("Google Geocoding API returned HTTP %s", resp.status_code)
    except (httpx.HTTPError, ValueError):
        logger.warning("Google Geocoding API request failed", exc_info=True)

    return ReverseGeocodeResponse(lat=lat, lng=lng, status="unavailable")
