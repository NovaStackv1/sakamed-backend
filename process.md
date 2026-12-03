# Backend 2 — Pharmacy & Inventory: Task README

> **Lane:** Registration, approval, stock, CSV import (README §15).
> **Owner files:** `routers/pharmacies.py`, `routers/inventory.py`, `services/csv_importer.py`, `schemas/pharmacies.py`, `schemas/inventory.py`, `tests/test_pharmacies.py`, `tests/test_inventory.py`, `tests/test_csv_importer.py`.
> **Not yours:** `supabase/migrations/`, `core/*`, `main.py`, `services/medicine_matcher.py`, seed scripts. Need a DB change → ask Backend 1.

---

## Table of contents

1. [Scope](#1-scope)
2. [Endpoints you own](#2-endpoints-you-own)
3. [Dependencies and packages](#3-dependencies-and-packages)
4. [Data contracts](#4-data-contracts)
5. [File-by-file task list](#5-file-by-file-task-list)
6. [Validation rules](#6-validation-rules)
7. [Error codes](#7-error-codes)
8. [Test plan](#8-test-plan)
9. [Checkpoints (tied to §15)](#9-checkpoints-tied-to-15)
10. [Cross-lane contracts to confirm Day 1](#10-cross-lane-contracts-to-confirm-day-1)
11. [Definition of done](#11-definition-of-done)
12. [Common traps](#12-common-traps)

---

## 1. Scope

You build the **pharmacy lifecycle and stock management API**:

- A pharmacy registers (status `pending`).
- An admin approves or rejects it.
- An approved pharmacy reads and edits its own stock.
- A pharmacy bulk-uploads stock via CSV.

You do **not** build: nearby search, orders, AI, auth helpers, DB migrations, seed data.

---

## 2. Endpoints you own

| #   | Method  | Path                               | Role     | Purpose                     |
| --- | ------- | ---------------------------------- | -------- | --------------------------- |
| 1   | `POST`  | `/api/v1/pharmacies`               | pharmacy | Register (status `pending`) |
| 2   | `GET`   | `/api/v1/pharmacies/me`            | pharmacy | View own details + status   |
| 3   | `PATCH` | `/api/v1/pharmacies/me`            | pharmacy | Edit own editable fields    |
| 4   | `GET`   | `/api/v1/admin/pharmacies?status=` | admin    | List pharmacies by status   |
| 5   | `PATCH` | `/api/v1/admin/pharmacies/{id}`    | admin    | Approve / reject            |
| 6   | `GET`   | `/api/v1/inventory`                | pharmacy | Own stock                   |
| 7   | `PUT`   | `/api/v1/inventory/{medicine_id}`  | pharmacy | Set status + price          |
| 8   | `POST`  | `/api/v1/inventory/import`         | pharmacy | CSV upload                  |

Plus one internal service: `services/csv_importer.py` (`import_rows(csv_text) -> (rows, errors)`).

---

## 3. Dependencies and packages

### Install

```bash
pip install -r requirements.txt
```

`requirements.txt` is owned by Backend 4. **Do not edit it.** If a package is missing, tell Backend 4.

One package is your responsibility to verify because your CSV endpoint will not work without it:

```bash
pip install python-multipart      # required by FastAPI for UploadFile / File
```

### Verify on Day 1

```bash
python -c "import fastapi, pydantic, multipart; print('web ok')"
python -c "import pytest, pytest_asyncio, httpx; print('test ok')"
```

### What you import (don't reinstall)

| Import                                                            | Owner     |
| ----------------------------------------------------------------- | --------- |
| `fastapi` (`APIRouter`, `Depends`, `UploadFile`, `File`, `Query`) | stack     |
| `pydantic` (`BaseModel`, `Field`, `Literal`)                      | stack     |
| `csv`, `io` (stdlib)                                              | stdlib    |
| `from core.security import require_role, get_current_user`        | Backend 1 |
| `from core.db import get_db`                                      | Backend 1 |
| `from core.errors import api_error`                               | Backend 4 |
| `from services.medicine_matcher import match_medicine`            | Backend 4 |

### What you must **not** install or touch

`supabase`, `psycopg`, `anthropic`, `rapidfuzz`, `pillow`, `PyJWT`, `pydantic-settings`, `httpx` — all owned by other lanes or already handled by `core/*`. You call their helpers, not the libraries.

---

## 4. Data contracts

### Enums (fixed, don't add values)

```python
StockStatus    = Literal["in_stock", "low", "out"]
PharmacyStatus = Literal["pending", "approved", "rejected"]
AdminAction    = Literal["approve", "reject"]
```

### Pharmacy entity (API shape)

```python
{
  "id": "uuid", "owner_id": "uuid",
  "name": "str", "ppb_license_no": "str",
  "phone": "str", "address": "str",
  "lat": float, "lng": float,
  "opening_hours": "str",
  "status": "pending" | "approved" | "rejected",
  "rejection_reason": "str | null",
  "offers_delivery": bool, "delivery_fee": int,
  "created_at": "ISO8601 UTC"
}
```

PostGIS `location` → **flatten** to `lat`/`lng` on read. Never expose the raw point.

### Inventory row

```python
{
  "id": "uuid", "pharmacy_id": "uuid", "medicine_id": "uuid",
  "name": "str", "strength": "str",
  "status": "in_stock" | "low" | "out",
  "price": int, "updated_at": "ISO8601 UTC"
}
```

### Request bodies

**`POST /pharmacies`**

```json
{
  "name": "Sample Pharmacy",
  "ppb_license_no": "PPB-XXXX",
  "phone": "+254700000000",
  "address": "Near the university gate",
  "lat": 0.05,
  "lng": 37.65,
  "opening_hours": "Mon-Sat 8:00-20:00",
  "offers_delivery": true,
  "delivery_fee": 100
}
```

**`PATCH /admin/pharmacies/{id}`**

```json
{ "action": "approve" }
{ "action": "reject", "reason": "Licence expired" }
```

**`PUT /inventory/{medicine_id}`**

```json
{ "status": "in_stock", "price": 350 }
```

**`POST /inventory/import`** — multipart, field `file` (CSV):

```csv
medicine_name,strength,status,price
Amoxicillin,500mg,in_stock,350
Paracetamol,500mg,low,50
```

Response:

```json
{
  "imported": 48,
  "failed": [
    { "row": 7, "reason": "Could not match medicine name 'amoxcilin 5oo'" }
  ]
}
```

`row` is the **1-based line number including the header** (row 2 = first data row).

---

## 5. File-by-file task list

### 5.1 `schemas/pharmacies.py`

```python
from pydantic import BaseModel, Field
from typing import Literal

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

class PharmacyUpdate(BaseModel):
    name: str | None = None
    phone: str | None = None
    address: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    opening_hours: str | None = None
    offers_delivery: bool | None = None
    delivery_fee: int | None = Field(default=None, ge=0)

class PharmacyAdminAction(BaseModel):
    action: Literal["approve", "reject"]
    reason: str | None = None

class PharmacyOut(BaseModel):
    id: str; owner_id: str
    name: str; ppb_license_no: str; phone: str; address: str
    lat: float; lng: float; opening_hours: str
    status: PharmacyStatus; rejection_reason: str | None
    offers_delivery: bool; delivery_fee: int
    created_at: str
```

### 5.2 `schemas/inventory.py`

```python
from pydantic import BaseModel, Field
from typing import Literal

StockStatus = Literal["in_stock", "low", "out"]

class InventoryUpdate(BaseModel):
    status: StockStatus
    price: int = Field(ge=0)

class InventoryRow(BaseModel):
    id: str; pharmacy_id: str; medicine_id: str
    name: str; strength: str
    status: StockStatus; price: int; updated_at: str

class InventoryList(BaseModel):
    items: list[InventoryRow]

class ImportRowError(BaseModel):
    row: int; reason: str

class ImportResult(BaseModel):
    imported: int; failed: list[ImportRowError]
```

### 5.3 `routers/pharmacies.py`

Implement the five pharmacy/admin endpoints. Behaviour:

| Endpoint                       | Behaviour                                                                                                                                                                                                         |
| ------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `POST /pharmacies`             | `require_role("pharmacy")`; reject if owner already has a pharmacy (422); reject duplicate `ppb_license_no` (422); insert with `status="pending"`; location as `SRID=4326;POINT(lng lat)`; return 201 with entity |
| `GET /pharmacies/me`           | Look up by `owner_id=user.id`; 404 if none; return full entity **including** status and rejection reason                                                                                                          |
| `PATCH /pharmacies/me`         | Whitelist editable fields; reject any of `status`, `rejection_reason`, `ppb_license_no`, `owner_id` in body → 422; rebuild location if `lat`/`lng` present; keep status unchanged                                 |
| `GET /admin/pharmacies`        | `require_role("admin")`; validate `status` against enum; default order `created_at ASC`; return `{"pharmacies": [...]}`                                                                                           |
| `PATCH /admin/pharmacies/{id}` | `require_role("admin")`; target must be `pending` else 422; `approve` sets `approved` + null reason; `reject` requires non-empty reason else 422                                                                  |

### 5.4 `routers/inventory.py`

| Endpoint                       | Behaviour                                                                                                                                                                                                                                                                                                                                            |
| ------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GET /inventory`               | `require_role("pharmacy")`; resolve pharmacy; if not approved → `{"items": []}` (do **not** 403); join medicines for `name`/`strength`; sort by name                                                                                                                                                                                                 |
| `PUT /inventory/{medicine_id}` | `require_role("pharmacy")`; pharmacy must be `approved` else 403 `pharmacy_not_approved`; validate price rules (see §6); upsert on `(pharmacy_id, medicine_id)`; **set `updated_at = now()` explicitly**; return row                                                                                                                                 |
| `POST /inventory/import`       | pharmacy must be `approved`; reject content-type not in `{text/csv, application/vnd.ms-excel, text/plain}` → 400 `invalid_csv`; reject > 2 MB → 400 `invalid_csv`; decode UTF-8 with `errors="replace"`; call `csv_importer.import_rows`; bulk-upsert parsed rows for this pharmacy with `updated_at=now()`; return `ImportResult` shape **exactly** |

### 5.5 `services/csv_importer.py`

Pure functions only (no DB, no FastAPI). Signature:

```python
def import_rows(csv_text: str) -> tuple[list[ParsedRow], list[RowError]]: ...
```

Per-row processing:

1. `match = match_medicine(f"{medicine_name} {strength}".strip())`.
2. If `match is None` or `match["confidence"] < 0.6` → `RowError(row=i, reason=f"Could not match medicine name '{original}'")`, continue.
3. Normalise status: `in stock → in_stock`, `instock → in_stock`, `outofstock → out`, `out of stock → out`, `low stock → low`. Unknown → `RowError(row, "Invalid status")`.
4. Parse price: strip `KES`, `,`, spaces; `int(float(...))`. Invalid/negative → `RowError(row, "Invalid price")`.
5. Apply the same price/status rule as `PUT`: if `status == "out"`, `price >= 0`; otherwise `price > 0`.
6. Duplicate `medicine_id` in file → last row wins.
7. Header problems (missing required column) → raise `InvalidCSV`; router catches → 400 `invalid_csv`.
8. Empty file → `([], [])` (no error).

---

## 6. Validation rules

| Rule                                                                                                    | Where                            | On fail                     |
| ------------------------------------------------------------------------------------------------------- | -------------------------------- | --------------------------- |
| One pharmacy per owner                                                                                  | `POST /pharmacies`               | 422 `validation_error`      |
| Unique `ppb_license_no`                                                                                 | `POST /pharmacies`               | 422 `validation_error`      |
| Lat/lng ranges                                                                                          | Pydantic `Field(ge/le)`          | 422                         |
| Forbidden fields in `PATCH /pharmacies/me` (`status`, `rejection_reason`, `ppb_license_no`, `owner_id`) | router                           | 422 `validation_error`      |
| `status` query value valid                                                                              | `GET /admin/pharmacies`          | 422 `validation_error`      |
| `reason` non-empty on reject                                                                            | `PATCH /admin/pharmacies/{id}`   | 422 `validation_error`      |
| Admin acts only on `pending`                                                                            | `PATCH /admin/pharmacies/{id}`   | 422 `validation_error`      |
| Stock edit requires approved pharmacy                                                                   | `PUT` + `POST /inventory/import` | 403 `pharmacy_not_approved` |
| `price >= 0` always                                                                                     | `InventoryUpdate`                | 422                         |
| `price > 0` unless `status == "out"`                                                                    | router (cross-field)             | 422 `validation_error`      |
| CSV content-type                                                                                        | router                           | 400 `invalid_csv`           |
| CSV size ≤ 2 MB                                                                                         | router                           | 400 `invalid_csv`           |
| CSV header has required columns                                                                         | service                          | 400 `invalid_csv`           |

Use `api_error(code, message, status_code)` for anything beyond plain Pydantic field errors, so the response shape matches §8.

---

## 7. Error codes

Only these codes, only from your lane:

| Code                    | HTTP | When                                                      |
| ----------------------- | ---- | --------------------------------------------------------- |
| `unauthorized`          | 401  | helper-issued (no token)                                  |
| `forbidden`             | 403  | wrong role (helper)                                       |
| `not_found`             | 404  | pharmacy row missing                                      |
| `pharmacy_not_approved` | 403  | edit stock while not approved                             |
| `validation_error`      | 422  | bad body / bad query / forbidden field / cross-field rule |
| `invalid_csv`           | 400  | wrong type / too large / unreadable header                |
| `internal_error`        | 500  | DB write failure                                          |

Do not invent codes. If you think you need one, ask Backend 4 (owner of `core/errors.py`).

---

## 8. Test plan

Place under `tests/`. Use the `fake_token(role)` and `db` fixtures from `tests/conftest.py` (Backend 1). Do not write your own auth fixture — the whole point is to prove the real checks work (§13).

### `tests/test_pharmacies.py`

- [ ] `test_register_requires_pharmacy_role` — patient token → 403
- [ ] `test_register_requires_auth` — no token → 401
- [ ] `test_register_creates_pending` — 201, `status="pending"`
- [ ] `test_register_duplicate_owner` — second registration by same owner → 422
- [ ] `test_register_duplicate_licence` — two owners, same `ppb_license_no` → 422
- [ ] `test_register_invalid_lat_lng` — out-of-range → 422
- [ ] `test_get_me_not_found` — pharmacy user with no row → 404
- [ ] `test_get_me_includes_status_and_reason` — pending and rejected both visible
- [ ] `test_patch_me_cannot_change_status` — body with `status` → 422
- [ ] `test_patch_me_cannot_change_licence` — body with `ppb_license_no` → 422
- [ ] `test_patch_me_updates_location` — new `lat`/`lng` reflected in output
- [ ] `test_admin_list_pending_only` — filter works
- [ ] `test_admin_list_invalid_status` — `?status=foo` → 422
- [ ] `test_admin_approve_sets_status` — `status="approved"`, `rejection_reason=None`
- [ ] `test_admin_reject_requires_reason` — empty reason → 422
- [ ] `test_admin_reject_sets_reason` — reason persisted
- [ ] `test_admin_cannot_act_on_approved` — approve then approve → 422
- [ ] `test_admin_requires_admin_role` — pharmacy token → 403

### `tests/test_inventory.py`

- [ ] `test_get_inventory_requires_pharmacy` — patient token → 403
- [ ] `test_get_inventory_pending_returns_empty` — approved-gate is soft for read
- [ ] `test_put_inventory_requires_approved` — pending pharmacy → 403 `pharmacy_not_approved`
- [ ] `test_put_inventory_creates_row` — first PUT creates the row
- [ ] `test_put_inventory_updates_updated_at` — second PUT advances `updated_at`
- [ ] `test_put_inventory_cannot_touch_other_pharmacy` — pharmacy B token, pharmacy A's medicine → row for A untouched
- [ ] `test_put_inventory_price_rules` — `out`+0 ok; `in_stock`+0 → 422
- [ ] `test_put_inventory_invalid_status` — `"sold_out"` → 422

### `tests/test_csv_importer.py`

- [ ] `test_import_valid_csv` — all rows parsed, no errors
- [ ] `test_import_reports_bad_medicine` — one `RowError` with correct row number, others still parsed
- [ ] `test_import_invalid_status` — `RowError`
- [ ] `test_import_negative_price` — `RowError`
- [ ] `test_import_out_with_zero_price` — accepted
- [ ] `test_import_missing_header` — raises `InvalidCSV`
- [ ] `test_import_empty` — returns `([], [])`
- [ ] `test_import_crlf` — Windows line endings work
- [ ] `test_import_bom` — UTF-8 BOM stripped
- [ ] `test_import_duplicate_medicine_last_wins` — last row wins

### `tests/test_inventory.py` (CSV endpoint)

- [ ] `test_import_endpoint_happy_path` — `imported == N`, `failed == []`
- [ ] `test_import_endpoint_reports_bad_rows` — shape `{row, reason}`
- [ ] `test_import_endpoint_wrong_type` — PDF upload → 400 `invalid_csv`
- [ ] `test_import_endpoint_pending_pharmacy` — → 403 `pharmacy_not_approved`

Run:

```bash
pytest -v tests/test_pharmacies.py tests/test_inventory.py tests/test_csv_importer.py
```

---

## 9. Checkpoints (tied to §15)

| Checkpoint            | When                  | What must be true in your lane                                                                                                                                                         |
| --------------------- | --------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **C1: Foundations**   | Day 1, midday         | Router files registered in `main.py` (Backend 4 does this); stubs return sample JSON; `/docs` shows your 8 endpoints                                                                   |
| **C2: Milestone 1**   | Day 1, evening        | `POST /pharmacies` + `GET /admin/pharmacies` + `PATCH /admin/pharmacies/{id}` are **real**. Frontend can register → admin approves → patient search shows the pharmacy (via Backend 3) |
| **C3: Core complete** | Day 2, midday         | `GET /inventory` + `PUT /inventory/{medicine_id}` real                                                                                                                                 |
| **C4: Milestone 2**   | Day 2, evening        | `POST /inventory/import` real. Full path: register → approve → stock → search → order → accept works                                                                                   |
| **Feature freeze**    | Day 3 afternoon start | Bug fixes only, no new endpoints                                                                                                                                                       |

Announce each transition in the team chat: **"pharmacies router is real (endpoints 1–5, shape unchanged)"**. The Frontend Lead then confirms on screen before you mark it done.

---

## 10. Cross-lane contracts to confirm Day 1

Raise any mismatch in the team chat **within 30 minutes** (§13 "Blockers"). Do not build around it.

| Contract                                                          | With      | Ask                                                                                                             |
| ----------------------------------------------------------------- | --------- | --------------------------------------------------------------------------------------------------------------- |
| `UNIQUE (pharmacy_id, medicine_id)` on `inventory`                | Backend 1 | "Does this constraint exist? My upsert depends on it."                                                          |
| `UNIQUE` on `pharmacies.owner_id` and `pharmacies.ppb_license_no` | Backend 1 | "If absent, I'll enforce in-router — but please add so races can't slip."                                       |
| `location geography(Point, 4326)` column + spatial index          | Backend 1 | "Confirm the column name and how `get_db` returns it."                                                          |
| `updated_at timestamptz NOT NULL DEFAULT now()` on `inventory`    | Backend 1 | "Do you want me to set it explicitly in the router, or is a trigger enough? I'll set it explicitly either way." |
| `get_db` returns Supabase client or psycopg connection            | Backend 1 | "Which client am I getting, and is there an upsert helper?"                                                     |
| `match_medicine(text)` returns `{medicine_id, name, confidence}`  | Backend 4 | "Confirm the exact shape and the confidence threshold."                                                         |
| `api_error(code, message, status_code)` signature                 | Backend 4 | "Confirm signature and that `invalid_csv` is in the code list."                                                 |
| Router registration in `main.py`                                  | Backend 4 | "Please register my two routers once; I won't edit `main.py`."                                                  |

---

## 11. Definition of done

For each of your 8 endpoints:

- [ ] Appears in `/docs` with an example response
- [ ] Checks `require_role(...)` or `get_current_user`
- [ ] Validates input (Pydantic + cross-field `api_error`)
- [ ] Has at least one passing test (target: several — see §8)
- [ ] Stub replaced with real logic, **response shape unchanged**
- [ ] Frontend Lead confirmed it works on screen
- [ ] Announced in team chat

---

## 12. Common traps

1. **`ST_MakePoint(lng, lat)`** — longitude first. Swapping puts the pharmacy in the ocean (§9, §16).
2. **`GET /inventory` must not 403 for pending pharmacies** — return `{"items": []}` so the dashboard shows an empty table instead of an error.
3. **Set `updated_at = now()` explicitly** on every inventory write, not only insert. The "may be outdated" warning depends on it (§11, project guide §5.4).
4. **CSV row numbers start at 2** — the pharmacy will compare your error to their spreadsheet.
5. **Do not build a second matcher.** Call `match_medicine` from Backend 4.
6. **Do not hand-roll SELECT-then-INSERT** for `PUT /inventory` — race condition. Use the unique constraint + upsert.
7. **Do not silently drop forbidden fields** in `PATCH /pharmacies/me` — return 422 so the frontend learns the shape.
8. **Admin acts only on `pending`** — a double-click must return 422, not a silent no-op.
9. **Do not edit `requirements.txt`.** Missing package → tell Backend 4.
10. **Do not touch `main.py`, `core/*`, `supabase/*`.** Ask in chat, don't work around.

---

## Quick reference card

```
FILES YOU OWN
  routers/pharmacies.py      routers/inventory.py
  services/csv_importer.py
  schemas/pharmacies.py      schemas/inventory.py
  tests/test_pharmacies.py   tests/test_inventory.py   tests/test_csv_importer.py

FILES YOU READ (never edit)
  core/security.py   core/db.py   core/errors.py   core/config.py
  services/medicine_matcher.py
  main.py            requirements.txt
  supabase/migrations/**

PACKAGES
  already in requirements.txt (installed via pip install -r requirements.txt)
  + pip install python-multipart     # required for UploadFile

ENDPOINTS
  POST   /pharmacies
  GET    /pharmacies/me
  PATCH  /pharmacies/me
  GET    /admin/pharmacies?status=
  PATCH  /admin/pharmacies/{id}
  GET    /inventory
  PUT    /inventory/{medicine_id}
  POST   /inventory/import

```
