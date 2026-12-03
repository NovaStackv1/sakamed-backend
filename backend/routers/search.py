"""Patient search endpoints backed by PostGIS distance queries."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from core.config import settings
from core.db import query_all, query_one
from core.errors import AppError
from core.security import CurrentUser, require_role
from schemas.search import (
    NearbyPharmacyResult,
    NearbySearchResponse,
    NearbyStockItem,
    PharmacyDetailResponse,
    PharmacyDetailStockItem,
)
from services.order_rules import format_medicine_name, is_stock_stale

router = APIRouter(tags=["search"])

NEARBY_PHARMACIES_QUERY = """
    SELECT
        p.id AS pharmacy_id,
        p.name AS pharmacy_name,
        ST_Distance(p.location, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography) / 1000.0
            AS distance_km,
        ST_Y(p.location::geometry) AS lat,
        ST_X(p.location::geometry) AS lng,
        p.phone,
        p.offers_delivery,
        p.delivery_fee,
        m.id AS medicine_id,
        m.generic_name,
        m.strength,
        i.status AS stock_status,
        i.price,
        i.updated_at
    FROM public.pharmacies p
    JOIN public.inventory i ON i.pharmacy_id = p.id
    JOIN public.medicines m ON m.id = i.medicine_id
    WHERE p.status = 'approved'
      AND i.medicine_id = ANY(%s::uuid[])
      AND i.status IN ('in_stock', 'low')
      AND ST_DWithin(
            p.location,
            ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
            %s * 1000.0
          )
    ORDER BY distance_km ASC, m.generic_name ASC
"""

PHARMACY_DETAIL_QUERY = """
    SELECT
        p.id,
        p.name,
        p.address,
        p.phone,
        ST_Y(p.location::geometry) AS lat,
        ST_X(p.location::geometry) AS lng,
        p.opening_hours,
        p.offers_delivery,
        p.delivery_fee
    FROM public.pharmacies p
    WHERE p.id = %s AND p.status = 'approved'
"""

PHARMACY_INVENTORY_QUERY = """
    SELECT
        m.id AS medicine_id,
        m.generic_name,
        m.strength,
        m.form,
        m.requires_prescription,
        i.status,
        i.price,
        i.updated_at
    FROM public.inventory i
    JOIN public.medicines m ON m.id = i.medicine_id
    WHERE i.pharmacy_id = %s
    ORDER BY m.generic_name ASC, m.strength ASC NULLS LAST
"""


def _stale_after_hours() -> int:
    return int(getattr(settings, "stale_after_hours", 48))


@router.get("/pharmacies/nearby", response_model=NearbySearchResponse)
def search_nearby_pharmacies(
    medicine: list[UUID] = Query(..., min_length=1),
    lat: float = Query(default=0.05, ge=-90, le=90),
    lng: float = Query(default=37.65, ge=-180, le=180),
    radius: float | None = Query(default=None, gt=0, le=50),
    _: CurrentUser = Depends(require_role("patient")),
) -> NearbySearchResponse:
    """Return approved nearby pharmacies carrying requested medicines, ranked by match/distance."""
    radius_km = (
        radius if radius is not None else float(getattr(settings, "default_search_radius_km", 5.0))
    )
    medicine_ids = [str(med_id) for med_id in medicine]
    rows = query_all(
        NEARBY_PHARMACIES_QUERY,
        (lng, lat, medicine_ids, lng, lat, radius_km),
    )

    stale_hours = _stale_after_hours()
    grouped: dict[UUID, NearbyPharmacyResult] = {}

    for row in rows:
        pharmacy_id = UUID(str(row["pharmacy_id"]))
        entry = grouped.get(pharmacy_id)
        if entry is None:
            entry = NearbyPharmacyResult(
                id=pharmacy_id,
                name=row["pharmacy_name"],
                distance_km=round(float(row["distance_km"]), 2),
                lat=float(row["lat"]),
                lng=float(row["lng"]),
                phone=row["phone"],
                offers_delivery=bool(row["offers_delivery"]),
                delivery_fee=float(row["delivery_fee"]),
                items=[],
            )
            grouped[pharmacy_id] = entry

        entry.items.append(
            NearbyStockItem(
                medicine_id=UUID(str(row["medicine_id"])),
                name=format_medicine_name(row["generic_name"], row["strength"]),
                status=row["stock_status"],
                price=float(row["price"]) if row["price"] is not None else None,
                updated_at=row["updated_at"],
                is_stale=is_stock_stale(row["updated_at"], stale_after_hours=stale_hours),
            )
        )

    pharmacies = sorted(
        grouped.values(),
        key=lambda pharmacy: (-len(pharmacy.items), pharmacy.distance_km),
    )
    return NearbySearchResponse(pharmacies=pharmacies)


@router.get("/pharmacies/{pharmacy_id}", response_model=PharmacyDetailResponse)
def get_pharmacy_detail(
    pharmacy_id: UUID,
    _: CurrentUser = Depends(require_role("patient")),
) -> PharmacyDetailResponse:
    """Return full details and current inventory for an approved pharmacy."""
    pharmacy = query_one(PHARMACY_DETAIL_QUERY, (str(pharmacy_id),))
    if pharmacy is None:
        raise AppError("not_found", "Pharmacy not found", 404)

    stock_rows = query_all(PHARMACY_INVENTORY_QUERY, (str(pharmacy_id),))
    stale_hours = _stale_after_hours()
    items = [
        PharmacyDetailStockItem(
            medicine_id=UUID(str(row["medicine_id"])),
            name=format_medicine_name(row["generic_name"], row["strength"]),
            strength=row["strength"],
            form=row["form"],
            requires_prescription=bool(row["requires_prescription"]),
            status=row["status"],
            price=float(row["price"]) if row["price"] is not None else None,
            updated_at=row["updated_at"],
            is_stale=is_stock_stale(row["updated_at"], stale_after_hours=stale_hours),
        )
        for row in stock_rows
    ]

    return PharmacyDetailResponse(
        id=UUID(str(pharmacy["id"])),
        name=pharmacy["name"],
        address=pharmacy["address"],
        phone=pharmacy["phone"],
        lat=float(pharmacy["lat"]),
        lng=float(pharmacy["lng"]),
        opening_hours=pharmacy["opening_hours"],
        offers_delivery=bool(pharmacy["offers_delivery"]),
        delivery_fee=float(pharmacy["delivery_fee"]),
        items=items,
    )
