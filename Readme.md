# SakaMed Backend

> Find your medicine before you travel.

SakaMed helps patients find which nearby pharmacies currently have the medicines they need, so they stop wasting time and transport money on trips that end in "we don't have it". This repository folder contains the **backend API and AI services**. The frontend lives in its own folder and talks to this API.

**Pilot area:** Nchiru and the areas around our university.

---

## Table of contents

1. [What the backend does](#1-what-the-backend-does)
2. [Architecture](#2-architecture)
3. [Tech stack and why](#3-tech-stack-and-why)
4. [Project structure and file ownership](#4-project-structure-and-file-ownership)
5. [Quick start](#5-quick-start)
6. [Environment variables](#6-environment-variables)
7. [Authentication and roles](#7-authentication-and-roles)
8. [API reference](#8-api-reference)
9. [Database](#9-database)
10. [AI features](#10-ai-features)
11. [Business rules](#11-business-rules)
12. [Seeding and resetting data](#12-seeding-and-resetting-data)
13. [Testing](#13-testing)
14. [Deployment](#14-deployment)
15. [Team workflow](#15-team-workflow)
16. [Troubleshooting](#16-troubleshooting)
17. [Roadmap](#17-roadmap)

---

## 1. What the backend does

The backend serves three kinds of users:

| Role | What they do through the API |
|---|---|
| **Patient** | Searches for a medicine, finds nearby pharmacies with stock, uploads a prescription photo, requests delivery, tracks orders |
| **Pharmacy** | Registers with licence details, manages stock (one-tap status and CSV upload), accepts and updates delivery orders |
| **Admin** | Reviews pending pharmacy registrations and approves or rejects them |

Core responsibilities:

- **Pharmacy registration and approval** (PPB licence number captured and verified by an admin)
- **Inventory management** with a "last updated" time on every stock entry
- **Nearby search** using real geospatial queries (PostGIS), sorted by distance
- **Delivery orders** with a strict status flow
- **AI**: prescription photo to medicine list, and smart medicine search (typos, brand vs generic names, alternatives)

SakaMed is an **availability layer**. We do not hold stock, and we never give medical advice.

---

## 2. Architecture

```
Frontend (React)
   |-- Register / Login / Refresh --> FastAPI backend (/api/v1/auth/...)
   |-- Every request + token -------> FastAPI backend (this repo, /api/v1/...)
                                        |-- verifies the JWT and role
                                        |-- reads and writes PostgreSQL + PostGIS (Docker)
                                        |-- stores private prescriptions with signed URLs
                                        |-- calls the Gemini API (AI endpoints only)
```

**Integration rules (the contract with the frontend)**

1. **One door.** The frontend talks only to this API. It never reads database tables directly.
2. **Token on every request.** `Authorization: Bearer <token>`. The backend checks who the user is and what role they have.
3. **Same shape every time.** JSON in, JSON out, one error format for all endpoints.
4. **Contract first, code second.** Every endpoint returns sample data (a stub) before its real logic exists, so the frontend never waits.

The live contract is always the **`/docs`** page of the running backend (FastAPI generates it automatically). If this README and `/docs` disagree, `/docs` wins, and the README gets fixed.

---

## 3. Tech stack and why

| Part | Choice | Why |
|---|---|---|
| API framework | **FastAPI** (Python) | Fast to write, automatic `/docs` page doubles as the live contract, strong input validation with Pydantic |
| Database | **PostgreSQL** (Docker) | Self-hosted in Docker (`postgis/postgis:16-3.4`), full control, no vendor lock-in |
| Geospatial | **PostGIS** | "Nearby" is the core feature. PostGIS does distance queries correctly and quickly, instead of hand-written latitude and longitude maths |
| Login | **Self-hosted Auth** | Argon2id password hashing, short-lived HS256 JWTs, and rotating refresh tokens with reuse detection |
| File storage | **Local private storage** | Docker volume holding prescription photos behind short-lived HMAC-SHA256 signed URLs |
| AI | **Claude API** (vision) | Reads printed and handwritten prescriptions and returns structured JSON we can validate |
| Fuzzy matching | **RapidFuzz** | Fast, simple matching of messy medicine names to our standard list |
| Hosting | **Render** (API), **Supabase** (data) | Free tiers, deploy straight from GitHub |

**Engineering decisions worth knowing**

- *Why a separate FastAPI service instead of letting the frontend call Supabase directly?* One contract to agree on, one place to enforce business rules (order transitions, prescription checks), and the AI key stays private on the server.
- *Why PostGIS and not distance maths in Python?* The database can use a spatial index, so the nearby query stays fast as pharmacies grow, and it handles the curvature of the earth.
- *Why stubs first?* The frontend and backend are built in parallel. Stubs return the agreed sample JSON so screens can be built on Day 1.
- *Why one owner per file?* It removes most merge conflicts in a team of five working for three days.

---

## 4. Project structure and file ownership

```
backend/
  main.py                 App entry point, registers all routers (Backend 4)
  core/
    config.py             Settings loaded from environment variables (Backend 4)
    security.py           get_current_user, require_role (Backend 1)
    errors.py             Shared error format and handlers (Backend 4)
    db.py                 Psycopg connection pool (Backend 1)
    migrations.py         Idempotent SQL migration runner (Backend 1)
    rate_limit.py         Sliding-window rate limiter (Backend 1)
  routers/
    auth.py               /auth/* endpoints and /me (Backend 1)
    pharmacies.py         Registration, own details, admin approval (Backend 2)
    inventory.py          Stock read, update, CSV import (Backend 2)
    search.py             Nearby search, pharmacy detail (Backend 3)
    orders.py             Create, list, view, status updates (Backend 3)
    files.py              Private prescription upload & signed downloads (Backend 1/3)
    ai.py                 Prescription extract, smart medicine search (Backend 4)
  services/
    auth_service.py       Argon2id passwords, JWTs, rotating refresh tokens (Backend 1)
    storage.py            Private disk storage & HMAC-signed URLs (Backend 1)
    medicine_matcher.py   match_medicine(text), shared by import and search (Backend 4)
    prescription_reader.py  Gemini vision call and validation (Backend 4)
    csv_importer.py       Parsing and per-row errors (Backend 2)
    order_rules.py        Allowed status moves, order checks (Backend 3)
  schemas/                Pydantic request and response models (owner of the matching router)
  tests/                  pytest tests (owner of the matching router)
  Dockerfile
  requirements.txt
  .env.example

db/
  migrations/             SQL migration files (Backend 1 only)
  seed/                   Seed script (Backend 1)
docker-compose.yml        PostGIS + FastAPI stack
```

**Rule:** only the owner edits their files. Need a change in someone else's file? Ask in the team chat or open a pull request they review.

---

## 5. Quick start

### Prerequisites

- Docker & Docker Compose (recommended), or Python 3.11+ with PostgreSQL + PostGIS
- Git
- A Gemini API key (only needed to run the AI endpoints)

### Steps (Docker)

```bash
# 1. Clone the repository and prepare backend/.env
git clone <repo-url>
cd <repo-folder>
cp backend/.env.example backend/.env
# Fill in AUTH_JWT_SECRET, FILE_SIGNING_SECRET, and SEED_DEMO_PASSWORD in backend/.env

# 2. Start PostgreSQL + PostGIS and the FastAPI server (migrations run automatically)
docker compose up -d --build

# 3. Seed demo medicines, pharmacies, and accounts
docker compose exec api python ../db/seed/seed.py
```

### Check that it works

- Health check: open `http://localhost:8000/api/v1/health` (should return `{"status": "ok"}`)
- Live contract and playground: open `http://localhost:8000/docs`

### Suggested `requirements.txt`

```
fastapi
uvicorn[standard]
pydantic-settings
python-multipart
httpx
PyJWT
supabase
psycopg[binary]
rapidfuzz
pillow
anthropic
pytest
pytest-asyncio
```

Pin exact versions with `pip freeze > requirements.txt` once everything works, so everyone gets identical packages.

---

## 6. Environment variables

Copy `.env.example` to `.env`. **Never commit `.env`.** It is listed in `.gitignore`.

| Variable | Required | Description |
|---|---|---|
| `ENV` | yes | `local`, `dev` or `prod` |
| `DATABASE_URL` | yes | Postgres connection string, used for PostGIS queries |
| `AUTH_JWT_SECRET` | yes | Secret used to sign HS256 access tokens (32+ chars in `dev`/`prod`) |
| `AUTH_ACCESS_TOKEN_MINUTES` | no | Access token lifetime in minutes (default `15`) |
| `AUTH_REFRESH_TOKEN_DAYS` | no | Refresh token lifetime in days (default `30`) |
| `STORAGE_DIR` | no | Directory for private uploaded files (default `uploads`) |
| `FILE_SIGNING_SECRET` | no | Secret for HMAC-signed file URLs (falls back to `AUTH_JWT_SECRET` if unset) |
| `PUBLIC_API_URL` | no | Public base URL used in signed file URLs (default `http://localhost:8000`) |
| `GEMINI_API_KEY` | for AI | Gemini API key. Lives on the backend host only |
| `GEMINI_MODEL` | for AI | Model name to use for prescription reading |
| `ALLOWED_ORIGINS` | yes | Comma-separated frontend URLs allowed by CORS, for example `http://localhost:5173` |
| `MAX_UPLOAD_MB` | no | Maximum prescription image size (default `5`) |
| `DEFAULT_SEARCH_RADIUS_KM` | no | Default nearby radius (default `5`) |

`.env.example` (commit this one, with no real values):

```
ENV=local
DATABASE_URL=postgresql://sakamed:sakamed@127.0.0.1:5434/sakamed
AUTH_JWT_SECRET=
AUTH_ACCESS_TOKEN_MINUTES=15
AUTH_REFRESH_TOKEN_DAYS=30
STORAGE_DIR=uploads
FILE_SIGNING_SECRET=
FILE_URL_TTL_SECONDS=900
PUBLIC_API_URL=http://localhost:8000
SEED_DEMO_PASSWORD=
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.5-flash-lite
AI_TIMEOUT_SECONDS=20
AI_STUB_MODE=false
ALLOWED_ORIGINS=http://localhost:5173
MAX_UPLOAD_MB=5
DEFAULT_SEARCH_RADIUS_KM=5
STALE_AFTER_HOURS=48
```

---

## 7. Authentication and roles

Users register and log in directly through the FastAPI backend (`/api/v1/auth/register`, `/api/v1/auth/login`, `/api/v1/auth/refresh`, `/api/v1/auth/logout`, `/api/v1/auth/change-password`). Passwords are hashed with **Argon2id**; access tokens are short-lived HS256 JWTs, and refresh tokens are rotated on every use with reuse detection. The frontend sends the access token on every request:

```
Authorization: Bearer <token>
```

The backend verifies the token and looks up the user's role in the `profiles` table.

| Role | How it is created |
|---|---|
| `patient` | Default for every new signup |
| `pharmacy` | Chosen at signup or when registering a pharmacy. The pharmacy is **not visible to patients until approved** |
| `admin` | Created **manually** in the database. There is no public admin signup |

**Using the shared helpers in a router** (do not write your own token checks):

```python
from fastapi import APIRouter, Depends
from core.security import get_current_user, require_role

router = APIRouter()

@router.get("/inventory")
def my_inventory(user=Depends(require_role("pharmacy"))):
    # user.id and user.role are available here
    ...
```

---

## 8. API reference

Base path: `/api/v1`. The full, always-current version is at `/docs`.

### Conventions

- Ids are UUIDs. Times are ISO 8601 in UTC. Distances are in kilometres. Prices are in KES.
- Errors always look like this:

```json
{ "error": { "code": "not_found", "message": "Pharmacy not found" } }
```

- Status codes: `200` and `201` success, `400` bad input, `401` not logged in, `403` wrong role, `404` not found, `422` validation failed, `500` server error.

### Endpoints

| Area | Endpoint | Who can call | Owner | Purpose |
|---|---|---|---|---|
| Account | `GET /me` | any logged-in user | Backend 1 | Role and pharmacy status |
| Pharmacy | `POST /pharmacies` | pharmacy | Backend 2 | Register a pharmacy (status `pending`) |
| Pharmacy | `GET /pharmacies/me` | pharmacy | Backend 2 | View own details |
| Pharmacy | `PATCH /pharmacies/me` | pharmacy | Backend 2 | Edit own details |
| Admin | `GET /admin/pharmacies?status=` | admin | Backend 2 | List pharmacies by status |
| Admin | `PATCH /admin/pharmacies/{id}` | admin | Backend 2 | Approve or reject (reason on reject) |
| Stock | `GET /inventory` | pharmacy | Backend 2 | Own stock |
| Stock | `PUT /inventory/{medicine_id}` | pharmacy | Backend 2 | Set status and price |
| Stock | `POST /inventory/import` | pharmacy | Backend 2 | CSV upload |
| Search | `GET /pharmacies/nearby?medicine=&lat=&lng=&radius=` | patient | Backend 3 | Nearby pharmacies with stock |
| Search | `GET /pharmacies/{id}` | patient | Backend 3 | Pharmacy page with stock |
| Orders | `POST /orders` | patient | Backend 3 | Create a delivery request |
| Orders | `GET /orders` | patient, pharmacy | Backend 3 | List own orders (patient) or incoming orders (pharmacy) |
| Orders | `GET /orders/{id}` | patient, pharmacy | Backend 3 | One order |
| Orders | `PATCH /orders/{id}/status` | pharmacy (patient can cancel) | Backend 3 | Move an order forward |
| AI | `GET /medicines/search?q=` | anyone | Backend 4 | Smart medicine search |
| AI | `POST /prescriptions/extract` | patient | Backend 4 | Prescription photo to medicine list |
| Platform | `GET /health` | anyone | Backend 4 | Is the server up |

### Fixed values

| Name | Values |
|---|---|
| Stock status | `in_stock`, `low`, `out` |
| Pharmacy status | `pending`, `approved`, `rejected` |
| Order status | `requested`, `accepted`, `out_for_delivery`, `delivered`, `rejected`, `cancelled` |

**Allowed order moves**

```
requested        -> accepted | rejected      (pharmacy)
accepted         -> out_for_delivery         (pharmacy)
out_for_delivery -> delivered                (pharmacy)
requested        -> cancelled                (patient only)
```

Any other move returns `400` with code `invalid_status_transition`.

### Error codes

| Code | Meaning |
|---|---|
| `unauthorized` | Missing or invalid token |
| `forbidden` | Role not allowed for this endpoint |
| `not_found` | Resource does not exist (or is not visible to this user) |
| `validation_error` | Request body or query is invalid |
| `pharmacy_not_approved` | Pharmacy is still pending or was rejected |
| `delivery_not_offered` | Pharmacy does not offer delivery |
| `prescription_required` | An item needs a prescription image and none was given |
| `invalid_status_transition` | Order status move not allowed |
| `invalid_csv` | CSV file cannot be read |
| `ai_unavailable` | AI call failed or timed out. The frontend should offer manual entry |
| `internal_error` | Unexpected server error |

### Examples

**Nearby search**

```bash
curl "http://localhost:8000/api/v1/pharmacies/nearby?medicine=<medicine_id>&lat=0.05&lng=37.65&radius=5" \
  -H "Authorization: Bearer <token>"
```

```json
{
  "pharmacies": [
    {
      "id": "b1f0...",
      "name": "Sample Pharmacy",
      "distance_km": 1.2,
      "lat": 0.05,
      "lng": 37.65,
      "phone": "+254700000000",
      "offers_delivery": true,
      "delivery_fee": 100,
      "items": [
        {
          "medicine_id": "a2c4...",
          "name": "Amoxicillin 500mg",
          "status": "in_stock",
          "price": 350,
          "updated_at": "2026-12-03T08:30:00Z"
        }
      ]
    }
  ]
}
```

The coordinates above are example values. The frontend shows a "may be outdated" warning when `updated_at` is old.

**Register a pharmacy**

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

Response: `201` with the pharmacy and `"status": "pending"`.

**Create an order**

```json
{
  "pharmacy_id": "b1f0...",
  "items": [{ "medicine_id": "a2c4...", "quantity": 2 }],
  "delivery_address": "Gate B, near the university",
  "patient_phone": "+254700000000",
  "prescription_url": null
}
```

**Extract a prescription** (multipart form upload)

```bash
curl -X POST "http://localhost:8000/api/v1/prescriptions/extract" \
  -H "Authorization: Bearer <token>" \
  -F "image=@prescription.jpg"
```

```json
{
  "needs_review": true,
  "items": [
    {
      "raw_text": "Amox 500 tds",
      "medicine_id": "a2c4...",
      "name": "Amoxicillin 500mg",
      "quantity": null,
      "confidence": 0.9
    }
  ]
}
```

`needs_review` is always `true`. The patient must confirm or edit the list before searching or ordering.

**CSV import for pharmacies** (`POST /inventory/import`, multipart)

Expected columns:

```csv
medicine_name,strength,status,price
Amoxicillin,500mg,in_stock,350
Paracetamol,500mg,low,50
```

Response (rows that fail are reported, the rest still import):

```json
{
  "imported": 48,
  "failed": [
    { "row": 7, "reason": "Could not match medicine name 'amoxcilin 5oo'" }
  ]
}
```

---

## 9. Database

Schema changes live in `db/migrations/` as numbered SQL files and are applied automatically by `python -m core.migrations`. **Only Backend 1 changes tables.** Need a new column? Ask in the team chat.

| Table | Key fields |
|---|---|
| `profiles` | `id`, `role` (`patient`, `pharmacy`, `admin`), `full_name`, `phone` |
| `pharmacies` | `id`, `owner_id`, `name`, `ppb_license_no`, `phone`, `address`, `location` (PostGIS point), `opening_hours`, `status`, `rejection_reason`, `offers_delivery`, `delivery_fee` |
| `medicines` | `id`, `generic_name`, `brand_names` (array), `strength`, `form`, `requires_prescription` |
| `inventory` | `id`, `pharmacy_id`, `medicine_id`, `status`, `price`, `updated_at` |
| `orders` | `id`, `patient_id`, `pharmacy_id`, `status`, `delivery_address`, `delivery_location`, `patient_phone`, `prescription_image_url`, `notes`, `created_at` |
| `order_items` | `id`, `order_id`, `medicine_id`, `quantity` |

### Nearby search with PostGIS

Pharmacy locations are stored as a PostGIS `geography(Point, 4326)` with a spatial index. A simplified version of the query:

```sql
SELECT
  p.id,
  p.name,
  ST_Distance(p.location, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography) / 1000 AS distance_km
FROM pharmacies p
WHERE p.status = 'approved'
  AND ST_DWithin(
        p.location,
        ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography,
        :radius_km * 1000
      )
ORDER BY distance_km;
```

Two things that often go wrong:

- `ST_MakePoint` takes **longitude first, then latitude**. Swapping them puts pharmacies in the wrong country.
- With the `geography` type, distances are in **metres**, so divide by 1000 for km.

### Security rules

- Only `approved` pharmacies are visible to patients.
- Pharmacies can read and write only their own stock and see only orders addressed to them.
- Patients see only their own orders.
- Prescription images are stored privately on disk (`STORAGE_DIR`) and accessed only via short-lived HMAC-signed URLs.

---

## 10. AI features

All AI calls run on the backend. The Claude API key never reaches the browser.

### Prescription reader

Flow:

1. The patient uploads a photo to `POST /prescriptions/extract`.
2. The backend checks file type and size, and downsizes large images.
3. The image goes to Claude with instructions to return **only JSON**: raw text, medicine name, strength, quantity.
4. The backend **validates the JSON** and matches each name to our `medicines` table with `match_medicine`.
5. The response always has `needs_review: true`. The patient confirms or edits the list.

Minimal shape of the call (`services/prescription_reader.py`):

```python
import base64
from anthropic import Anthropic
from core.config import settings

client = Anthropic(api_key=settings.anthropic_api_key)

def read_prescription(image_bytes: bytes, media_type: str) -> str:
    response = client.messages.create(
        model=settings.anthropic_model,
        max_tokens=1000,
        system=(
            "You read medical prescriptions. Return ONLY valid JSON: "
            '{"items":[{"raw_text":"","name":"","strength":"","quantity":null}]}. '
            "If unreadable, return an empty items list. Never guess."
        ),
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {
                    "type": "base64",
                    "media_type": media_type,
                    "data": base64.b64encode(image_bytes).decode(),
                }},
                {"type": "text", "text": "List the medicines on this prescription."},
            ],
        }],
    )
    return response.content[0].text
```

Always strip any code fences and parse with `json.loads` inside a `try` block. If parsing or the API call fails, return `ai_unavailable`.

### Smart search and `match_medicine`

`match_medicine(text)` (`services/medicine_matcher.py`) turns messy input into a standard medicine:

1. Lowercase and clean the text.
2. Check brand names and aliases (Panadol maps to paracetamol).
3. Fuzzy match against `generic_name` and `brand_names` with RapidFuzz.
4. Return the best match and a confidence score, or nothing if confidence is low.

It is shared by `/medicines/search`, the prescription reader and the CSV importer. `/medicines/search` also returns **in-stock alternatives with the same active ingredient**, labelled as suggestions.

### Safety rules for AI (do not remove)

- AI output is **always a suggestion**. The patient confirms the extracted list, and the pharmacist confirms any substitution.
- Never auto-place an order from AI output.
- Show only availability and price. No dosing advice, no diagnosis, anywhere in the API.
- If the AI fails or times out, return `ai_unavailable`. The app must still work with manual entry.

---

## 11. Business rules

- Only **approved** pharmacies appear in search.
- A pharmacy can only see and edit its **own** stock and orders.
- Prescription-only medicines (`requires_prescription = true`) need a prescription image on the order, otherwise `prescription_required`.
- An order can only be placed with a pharmacy that offers delivery (`delivery_not_offered` otherwise).
- Every stock change updates `updated_at`.
- Payment is **pay on delivery** in the MVP. No payment integration yet.
- Prescription images are health data. Store them privately, share only with the chosen pharmacy.

---

## 12. Seeding and resetting data

The demo needs real-looking data, so an empty app is never shown.

```bash
# Load medicines, pharmacies and demo accounts
python ../db/seed/seed.py

# Wipe demo data and reload it (use before every demo run)
python ../db/seed/seed.py --reset
```

Demo accounts created by the seed script (passwords are shared privately in the team chat):

| Role | Use |
|---|---|
| Patient | Demo search, prescription upload, order |
| Pharmacy | Demo stock update and order handling |
| Admin | Demo pharmacy approval |

---

## 13. Testing

```bash
pytest -v
```

Minimum tests every router owner writes:

- The endpoint works for the correct role.
- It returns `403` for the wrong role and `401` without a token.
- Input validation returns `422` for bad data.
- Business rules hold: a pharmacy cannot edit another pharmacy's stock, bad order moves are rejected, a prescription-only item without an image is rejected.

Manual testing: use the interactive page at `/docs`. Click **Authorize**, paste a token, and try each endpoint.

---

## 14. Deployment

The backend runs on **Render**, deployed from the `dev` branch.

| Setting | Value |
|---|---|
| Root directory | `backend` |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/api/v1/health` |
| Environment variables | Everything from section 6, set in the Render dashboard |

After deploying:

1. Open `<your-url>/docs` and confirm the contract page loads.
2. Add the frontend's public URL to `ALLOWED_ORIGINS`, otherwise the browser blocks requests (CORS).
3. Send the base URL to the Frontend Lead so they can set `VITE_API_URL`.

Free tiers can "sleep" when idle, so the first request may be slow. Open the app once a few minutes before a demo.

---

## 15. Team workflow

### Lanes

Replace the placeholders with real names.

| Lane | Person | Owns |
|---|---|---|
| Backend 1: Data and Security | `<name>` | Database, PostGIS, roles, security helpers, seed data |
| Backend 2: Pharmacy and Inventory | `<name>` | Registration, approval, stock, CSV import |
| Backend 3: Search and Orders | `<name>` | Nearby search, pharmacy detail, orders |
| Backend 4: AI and Platform | `<name>` | Skeleton, deployment, AI endpoints, `/docs` |
| Frontend Lead | `<name>` | Whole frontend |

### Rules

- **Branches:** work on a feature branch (for example `feature/orders-status`), open a pull request into `dev`, get one quick review (10 minutes). `dev` must always run.
- **One owner per file.** See section 4.
- **Database changes** go through Backend 1 as migration files.
- **Stub first:** when an endpoint becomes real, the owner replaces the stub **without changing the response shape**, then posts in the team chat what is now real.
- **Change rule:** adding a field is fine, just announce it. Renaming, removing or changing the type of a field needs the Frontend Lead's OK and a same-hour update of this contract.
- **Bug reports** from the frontend use this format: endpoint, request sent, response received, response expected. The owner replies within 30 minutes.
- **Secrets:** keys live in environment variables, never in the repo.

### An endpoint is done when

- [ ] It appears in `/docs` with an example
- [ ] It checks the token and the role
- [ ] It validates input
- [ ] It has at least one passing test
- [ ] The stub is replaced with real logic
- [ ] The Frontend Lead confirmed it works on screen

### Checkpoints

| When | Checkpoint | What must work |
|---|---|---|
| Day 1, midday | C1: Foundations | Database ready, skeleton deployed, stubs live, login and `/me` work |
| Day 1, evening | C2: Milestone 1 | Pharmacy registers, admin approves, patient finds it through real nearby search |
| Day 2, midday | C3: Core complete | Stock, CSV import and orders are real |
| Day 2, evening | C4: Milestone 2 | AI prescription flow works. Full path: photo, search, order, accept |
| Day 3, afternoon start | Feature freeze | Bug fixes only |

---

## 16. Troubleshooting

| Problem | Likely cause and fix |
|---|---|
| `401 unauthorized` on every request | Token missing, expired, or `AUTH_JWT_SECRET` changed. Log in again or call `/api/v1/auth/refresh` |
| Browser shows a CORS error | The frontend URL is missing from `ALLOWED_ORIGINS`. Add it and restart |
| Nearby search returns nothing | Pharmacies are still `pending`, the location column is empty, or latitude and longitude are swapped |
| Distances look wildly wrong | `ST_MakePoint` was called as (lat, lng). It must be (lng, lat) |
| `ai_unavailable` | `GEMINI_API_KEY` or `GEMINI_MODEL` is missing or wrong, the image is too large, or the model returned text that is not valid JSON |
| `ModuleNotFoundError` | Virtual environment not active, or `pip install -r requirements.txt` not run |
| Database connection fails | `DATABASE_URL` is wrong, or the Docker `db` container is not running (`docker compose up -d db`) |
| Render app is slow on first request | Free tier is waking up. Open it a few minutes before a demo |

---

## 17. Roadmap

After the MVP:

- M-Pesa payments (Daraja)
- In-app chat between patient and pharmacy
- Ratings and reviews
- SMS and WhatsApp notifications
- More areas beyond Nchiru
- Stock-out prediction and demand insights (needs historical data)
- Rider assignment and live delivery tracking

---

## Important notice

SakaMed shows **availability and price only**. It is not medical advice, and the pharmacist always makes the final decision on dispensing and substitutions. Prescriptions are health data: handle them according to the Kenya Data Protection Act.

## License

To be decided by the team.