from fastapi import APIRouter, Depends

pharmaciesRouter = APIRouter(
    prefix="/pharmacies",
    tags=["pharmacies"],
    responses={404: {"description": "Not found"}},
)

'''
One pharmacy per owner. If this owner_id already has a pharmacy, return validation_error ("You have already registered a pharmacy").

PPB licence not already used. If ppb_license_no exists on another row, return validation_error.

Validate lat/lng ranges: -90 <= lat <= 90, -180 <= lng <= 180. Pydantic does this via Field(ge=..., le=...).

Insert with status = "pending", rejection_reason = null. Location as PostGIS:

```python
# ST_MakePoint takes (lng, lat) — this is the mistake §9 warns about.
location = f"SRID=4326;POINT({body.lng} {body.lat})"
Return the row shaped as the Pharmacy entity.

On DB failure: internal_error, log the original.
'''
@pharmaciesRouter.post("", status_code=201)
def register_pharmacy(
    body: PharmacyCreate,
    user=Depends(require_role("pharmacy")),
    db=Depends(get_db),
):
    pass


'''
Logic: look up pharmacy by owner_id = user.id. Not found → not_found. Return full entity including status and rejection_reason, because the frontend shows "Pending approval" / "Rejected: …" screens (§10.3 pharmacy screens 8).
'''
@pharmaciesRouter.get("/me")
def get_my_pharmacy(user=Depends(require_role("pharmacy")), db=Depends(get_db)):
    pass




'''
Ignore any fields not present in the body.

Whitelist editable fields: name, phone, address, lat, lng, opening_hours, offers_delivery, delivery_fee.

If lat/lng present, rebuild the PostGIS point.

Never allow editing status, rejection_reason, ppb_license_no, owner_id. Reject those keys explicitly with validation_error — don't silently drop them.

If the pharmacy is currently approved, editing is still allowed (address change, hours) — do not reset status. Only Backend 1's migration decides if that's a policy. If in doubt, ask; default to "allow edits, keep status".
'''
@pharmaciesRouter.patch("/{pharmacy_id}/status", status_code=200)
def update_pharmacy_status(
    pharmacy_id: int,
    body: PharmacyStatusUpdate,
    user=Depends(require_role("admin")),
    db=Depends(get_db),
):
    pass



adminRouter = APIRouter(
    prefix="/admin/pharmacies",
    tags=["admin-pharmacies"],
    responses={404: {"description": "Not found"}},
)

'''
Validate status against the enum; anything else → validation_error.

Default sort: created_at ASC (oldest pending first — the admin works a queue).

Return { "pharmacies": [...] }
'''

@adminRouter.get("")
def list_pharmacies(
    status: str | None = None,     # pending | approved | rejected | None
    user=Depends(require_role("admin")),
    db=Depends(get_db),
):
    pass

