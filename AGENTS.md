# AGENTS.md — SakaMed Backend

Instructions and project context for AI coding agents working in `sakamed-backend`.

## 1. Project Overview

SakaMed is a mobile-first medicine availability and delivery-request platform (pilot around Nchiru and the university, default radius `5 km`). This repository contains the **FastAPI backend API, AI services, and Supabase SQL/seed assets**. The React frontend lives in a separate repository and talks only to this API (plus Supabase Auth for login).

### Core Product Guardrails (Never Violate)
- **Availability and price layer only.** Never add medical advice, diagnosis, or dosing recommendations anywhere in API responses, prompts, or docs.
- **AI suggests, humans confirm.** Prescription extraction (`POST /api/v1/prescriptions/extract`) and smart search alternatives are suggestions only. Never auto-place orders from AI output.
- **Graceful AI fallback.** On model timeout, provider error, or invalid JSON, return HTTP error code `ai_unavailable` so the UI falls back to manual entry.
- **Keep secrets server-side.** Never expose `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `DATABASE_URL`, or `ANTHROPIC_API_KEY` to clients or commit `.env` files.

---

## 2. Repository Structure & Ownership

Respect the **one-owner-per-file** rule to avoid merge conflicts unless explicitly asked to work across lanes:

```text
.github/workflows/ci.yml         # CI pipeline (lint + test on PRs to dev/main)
documentation/
  prd.md                         # Product Requirements Document
  plan.md                        # 3-day backend execution plan & checkpoints
Readme.md                        # Architecture & API reference
supabase/
  migrations/                    # Numbered SQL migrations (Backend 1 only)
  seed/                          # Seed CSVs and reset/reseed script (Backend 1)
backend/
  main.py                        # App entrypoint, router registration, CORS, error handler (Backend 4)
  pyproject.toml                 # Ruff & Pytest configuration
  requirements.txt               # Python dependencies
  .env.example                   # Environment variable template
  core/
    config.py                    # Pydantic settings from env vars (Backend 4)
    db.py                        # Shared Supabase/Postgres client (Backend 1)
    security.py                  # get_current_user, require_role (Backend 1)
    errors.py                    # Shared error format & exception handlers (Backend 4)
  routers/
    auth.py                      # GET /me (Backend 1)
    pharmacies.py                # Registration, /me, and /admin/pharmacies* (Backend 2)
    inventory.py                 # Stock read/update, CSV import (Backend 2)
    search.py                    # Nearby search, pharmacy detail (Backend 3)
    orders.py                    # Create, list, view, status transitions (Backend 3)
    ai.py                        # Smart medicine search, prescription extract, /health (Backend 4)
  services/
    medicine_matcher.py          # Shared match_medicine(text) helper (Backend 4)
    prescription_reader.py       # Claude vision call & strict JSON validation (Backend 4)
    csv_importer.py              # CSV parsing & per-row error reporting (Backend 2)
    order_rules.py               # Allowed order state transitions & checks (Backend 3)
  schemas/                       # Pydantic request/response models (matches router owner)
  tests/                         # Pytest suite (test_health.py + per-lane test files)
```

---

## 3. Tech Stack & Local Commands

- **Runtime:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2 (`pydantic-settings`)
- **Data & Auth:** Supabase (PostgreSQL + PostGIS, Auth JWTs, Private Storage, Row Level Security)
- **AI & Matching:** Anthropic Claude Vision API (`ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`), `rapidfuzz`, `pillow`

Run backend commands from `backend/`:

```bash
# Setup
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Run API locally (Swagger contract at http://localhost:8000/docs)
uvicorn main:app --reload --port 8000

# Lint & format check (must pass CI `lint` job)
ruff check .
ruff format --check .

# Auto-fix formatting when needed
ruff format .

# Run tests (must pass CI `test` job)
pytest -v
```

### Linting & Testing Rules (`backend/pyproject.toml`)
- Ruff targets `py311`, line length `100`, with rules `E`, `W`, `F`, `I`, `UP`, `B`, `SIM`, `S` (`B008` ignored for FastAPI `Depends()`/`Query()`/`File()`; `S101` ignored in `tests/**`).
- Pytest uses `testpaths = ["tests"]` and `pythonpath = ["."]`.
- Note: `pytest` exits with code `5` if zero tests are collected; ensure `tests/` contains passing tests when shipping functional code.

---

## 4. API & Domain Conventions

- **Base path:** `/api/v1` (live OpenAPI contract at `/docs`)
- **Units & formats:** UUID IDs, UTC ISO 8601 timestamps, distances in kilometres (`km`), prices in `KES`.
- **Standard error shape (all endpoints):**
  ```json
  { "error": { "code": "not_found", "message": "Pharmacy not found" } }
  ```
- **Error codes:** `unauthorized`, `forbidden`, `not_found`, `validation_error`, `conflict`, `pharmacy_not_approved`, `delivery_not_offered`, `prescription_required`, `invalid_status_transition`, `invalid_csv`, `ai_unavailable`, `rate_limited`, `internal_error`.
- **Fixed status enums:**
  - Stock status: `in_stock`, `low`, `out`
  - Pharmacy status: `pending`, `approved`, `rejected`
  - Order status: `requested`, `accepted`, `out_for_delivery`, `delivered`, `rejected`, `cancelled`
- **Allowed order transitions (`400 invalid_status_transition` otherwise):**
  - `requested` -> `accepted` | `rejected` (pharmacy)
  - `accepted` -> `out_for_delivery` (pharmacy)
  - `out_for_delivery` -> `delivered` (pharmacy)
  - `requested` -> `cancelled` (patient only)

---

## 5. Key Engineering & Security Rules

1. **Auth & Roles:** Always use `core.security.get_current_user` and `require_role(...)` in routers. Roles are `patient`, `pharmacy`, and `admin` (admin accounts are created manually in DB; never add a public admin signup).
2. **PostGIS Coordinates:** `ST_MakePoint(lng, lat)` takes **longitude first, then latitude** (`geography(Point, 4326)`). `ST_Distance` and `ST_DWithin` operate in **metres** (divide by `1000` for km; multiply km radius by `1000`).
3. **Pharmacy Visibility & Stock Freshness:** Only `approved` pharmacies appear in patient search. Every inventory update must refresh `updated_at`. Stock older than `STALE_AFTER_HOURS` (default `48`) is flagged as possibly outdated.
4. **Orders & Prescriptions:**
   - Orders are allowed only for `approved` pharmacies with `offers_delivery = true` and items currently `in_stock` or `low`.
   - Capture `price_at_order` on `order_items` at creation time.
   - Items with `requires_prescription = true` require a prescription image (`prescription_required` otherwise). Store prescription images in private Supabase Storage and serve via short-lived signed URLs to the patient and receiving pharmacy only.
5. **Database & RLS:** Schema changes belong in numbered SQL files under `supabase/migrations/`. Keep Supabase Row Level Security enabled on all tables alongside FastAPI role checks.
6. **Stubs & Contract Stability:** Never silently rename, remove, or change response field types once exposed; coordinate breaking changes with the Frontend Lead and update `/docs` + `Readme.md`.
7. **Code Cleanliness & Comments:** Write self-documenting code and avoid unnecessary comments. Add inline comments only to explain a non-obvious *why* (invariants, workarounds, or external constraints), never to restate *what* the code does.

---

## 6. Git, PR & CI Workflow

- **Target branch:** Open feature branches (e.g. `b1/rls`, `b2/csv-import`, `b3/orders-status`, `b4/rx-extract`) and submit PRs into **`dev`**.
- **Branch protection (`devprotect` on `dev`):**
  - Direct pushes/force pushes/deletions on `dev` are blocked.
  - PRs require up-to-date branches and passing CI status checks: **`lint`** and **`test`** (from `.github/workflows/ci.yml`), plus GitHub Code Quality results (`Errors` threshold).
- **Before opening or updating a PR:**
  - Run `ruff check .`, `ruff format --check .`, and `pytest -v` inside `backend/`.
  - Verify `.env` and `.idea/` are not staged (both are in root `.gitignore`).
