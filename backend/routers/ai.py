"""AI and search endpoints. Owner: Backend 4.

  GET  /medicines/search?q=         smart medicine search (typos, brands, alternatives)
  POST /prescriptions/extract       prescription photo -> medicine list

Set AI_STUB_MODE=true to return the sample data from the contract.
"""

from fastapi import APIRouter, Depends, File, Query, UploadFile

from core.config import settings
from core.security import require_role
from schemas.ai import (
    MedicineMatchOut,
    MedicineOut,
    MedicineSearchResponse,
    PrescriptionExtractResponse,
    PrescriptionItemOut,
)
from services.medicine_catalog import Medicine, find_in_stock_alternatives, get_catalog
from services.medicine_matcher import match_medicine, search_medicines
from services.prescription_reader import ExtractedItem, prepare_image, read_prescription

router = APIRouter(tags=["AI"])

# Module-level so tests can override it with app.dependency_overrides.
patient_only = require_role("patient")

STUB_SEARCH = MedicineSearchResponse(
    query="panadol",
    matches=[
        MedicineMatchOut(
            medicine_id="a2c4...", name="Paracetamol 500mg", strength="500mg", confidence=1.0
        )
    ],
    alternatives=[MedicineOut(medicine_id="c7d1...", name="Paracetamol 1000mg", strength="1000mg")],
)
STUB_PRESCRIPTION = PrescriptionExtractResponse(
    items=[
        PrescriptionItemOut(
            raw_text="Amox 500 tds",
            medicine_id="a2c4...",
            name="Amoxicillin 500mg",
            quantity=None,
            confidence=0.9,
        )
    ]
)


def _medicine_out(m: Medicine) -> MedicineOut:
    return MedicineOut(
        medicine_id=m.id,
        name=m.display_name,
        strength=m.strength,
        requires_prescription=m.requires_prescription,
    )


@router.get("/medicines/search", response_model=MedicineSearchResponse)
def search_medicine(q: str = Query(..., min_length=2, max_length=80)):
    """Typo- and brand-tolerant search. Open to everyone (no AI call, so it is fast and free)."""
    if settings.ai_stub_mode:
        return STUB_SEARCH

    results = search_medicines(q, get_catalog(), limit=5)
    alternatives = find_in_stock_alternatives(results[0].medicine) if results else []

    return MedicineSearchResponse(
        query=q,
        matches=[
            MedicineMatchOut(
                **_medicine_out(r.medicine).model_dump(), confidence=round(r.confidence, 2)
            )
            for r in results
        ],
        alternatives=[_medicine_out(m) for m in alternatives],
    )


def _to_response_item(item: ExtractedItem, catalog: list[Medicine]) -> PrescriptionItemOut:
    match = match_medicine(f"{item.name} {item.strength or ''}", catalog)
    if match is None:
        # Keep what Gemini read so the patient can fix it by hand.
        return PrescriptionItemOut(
            raw_text=item.raw_text,
            medicine_id=None,
            name=item.name,
            quantity=item.quantity,
            confidence=0.0,
        )
    return PrescriptionItemOut(
        raw_text=item.raw_text,
        medicine_id=match.medicine.id,
        name=match.medicine.display_name,
        quantity=item.quantity,
        confidence=round(match.confidence, 2),
    )


@router.post("/prescriptions/extract", response_model=PrescriptionExtractResponse)
def extract_prescription(image: UploadFile = File(...), _user=Depends(patient_only)):
    """Photo in, medicine list out. The patient must always review it (needs_review is true).

    A plain `def` on purpose: FastAPI runs it in a worker thread, so the slow AI call
    does not block other requests.
    """
    if settings.ai_stub_mode:
        return STUB_PRESCRIPTION

    raw = image.file.read(settings.max_upload_bytes + 1)  # read one byte extra to detect "too big"
    jpeg_bytes, media_type = prepare_image(raw, image.content_type)

    extracted = read_prescription(jpeg_bytes, media_type)

    catalog = get_catalog()
    items = [_to_response_item(item, catalog) for item in extracted.items]
    return PrescriptionExtractResponse(needs_review=True, items=items)
