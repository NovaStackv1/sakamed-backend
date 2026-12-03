from fastapi import APIRouter, Depends

inventoryRouter = APIRouter(
    prefix="/inventory",
    tags=["inventory"],
    responses={404: {"description": "Not found"}},
)

'''
Look up the pharmacy for user.id. Not found or not approved? Don't block here — a pending pharmacy still needs to see an empty table on its dashboard. Just return { "items": [] } if not approved.

Join inventory with medicines to expose name and strength.

Sort by name ASC so the pharmacy table is predictable.
'''
@invemtoryRouter.get("")
def my_inventory(user=Depends(require_role("pharmacy")), db=Depends(get_db)):
    pass




'''
Resolve pharmacy for user.id. Not found → not_found. Status must be approved → else pharmacy_not_approved (they can't edit stock before approval).

Validate status ∈ {in_stock, low, out} → else validation_error.

Validate price:

price >= 0

if status == "out", allow price = 0 (matches §8 example)

if status != "out", price > 0

Upsert into inventory on (pharmacy_id, medicine_id).

Always set updated_at = now() — this drives the "last updated" and "may be outdated" features (§11). Do not leave it to a DB trigger only; set it explicitly so it's obvious in the code review.

Return the full inventory row.

Ownership rule: you don't query "the inventory row for medicine_id" — you query "the row for (my_pharmacy_id, medicine_id)". A pharmacy can never touch another pharmacy's row because the lookup always pins pharmacy_id. This is the §13 test "a pharmacy cannot edit another pharmacy's stock".
'''

@router.put("/{medicine_id}")
def set_inventory(
    medicine_id: str,
    body: InventoryUpdate,          # { status, price }
    user=Depends(require_role("pharmacy")),
    db=Depends(get_db),
):
    pass


'''
Resolve pharmacy, require approved else pharmacy_not_approved.

Reject if file.content_type not in {"text/csv", "application/vnd.ms-excel", "text/plain"} → invalid_csv.

Reject files above a small cap (say 2 MB) with invalid_csv ("File too large").

content = await file.read() → decode UTF-8 with errors="replace" (don't fail on a stray byte).

Call csv_importer.import_rows(content) → (parsed_rows, row_errors).

Bulk-upsert parsed rows for this pharmacy; set updated_at = now() on every row.

Return exactly the shape in §8:

json
{
  "imported": 48,
  "failed": [
    { "row": 7, "reason": "Could not match medicine name 'amoxcilin 5oo'" }
  ]
}
row is the 1-based line number in the CSV including the header row (so row 2 is the first data row). This is what the pharmacy will see; get it right.

Rows that fail are reported; the rest still import. Never let one bad row 500 the request.
'''

@router.post("/import")
async def import_inventory(
    file: UploadFile = File(...),
    user=Depends(require_role("pharmacy")),
    db=Depends(get_db),
):
    pass