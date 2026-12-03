"""Request and response models for the AI endpoints (the contract with the frontend)."""

from pydantic import BaseModel


class MedicineOut(BaseModel):
    medicine_id: str
    name: str
    strength: str | None = None
    requires_prescription: bool = False


class MedicineMatchOut(MedicineOut):
    confidence: float


class MedicineSearchResponse(BaseModel):
    query: str
    matches: list[MedicineMatchOut]
    # Same active ingredient and in stock somewhere. Suggestions only.
    alternatives: list[MedicineOut]
    alternatives_note: str = "Suggestions only. A pharmacist must confirm any substitution."


class PrescriptionItemOut(BaseModel):
    raw_text: str
    medicine_id: str | None  # null when we could not match it: the patient edits it
    name: str
    quantity: int | None
    confidence: float


class PrescriptionExtractResponse(BaseModel):
    needs_review: bool = True  # always true: the patient confirms the list
    items: list[PrescriptionItemOut]
