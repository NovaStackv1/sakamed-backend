# SakaMed: Product Requirements Document

**Tagline:** Know before you go.
**Version:** 1.0 (hackathon MVP)
**Pilot area:** Nchiru and the surroundings of our university
**Build window:** 3 days
**Team:** 4 backend and AI members, 1 frontend lead
**Status:** Approved by the team, ready to build

---

## 1. Overview

SakaMed is a mobile-first web app that shows patients which nearby pharmacies currently have the medicines they need, so they stop wasting time and transport money on trips that end with "we don't have it."

Pharmacies register, get verified by an admin, and share their stock. Patients search by medicine name or upload a photo of a prescription, see who has stock on a list and a map, and then walk in, call, or request delivery.

SakaMed is **not** an online pharmacy and holds **no stock**. It is an availability layer on top of existing pharmacies. That makes pharmacies partners, not competitors, and it means the product works on its own: it does not need any hospital, insurer or distributor to agree to anything.

### 1.1 One sentence pitch

An honest, searchable, always-dated view of what every nearby pharmacy has in stock, with AI that turns a prescription photo into a shopping list.

### 1.2 Goal for Day 3

A deployed, demo-ready MVP running on realistic data from pharmacies around Nchiru that covers the full path: pharmacy registers, admin approves, pharmacy lists stock, patient searches, patient requests delivery, pharmacy fulfils it.

---

## 2. Problem statement

A patient carries a prescription, travels to a pharmacy, and finds the medicine is out of stock. They travel to the next pharmacy, and the next.

| Pain | Who feels it | Consequence |
|---|---|---|
| Failed trips cost fare (boda or matatu) and time | Patients, especially students and residents on tight budgets | Money lost, treatment delayed |
| No shared view of stock; the only way to know is to walk in or call | Patients | Guesswork |
| Customers who could be served by a neighbour, or who would pay for delivery, never find the pharmacy | Pharmacies | Lost sales |
| Prescriptions are handwritten, brand and generic names differ, spellings vary | Patients | Hard to search for the right thing |

Current alternatives are calling around, asking friends, and walking from shop to shop. None of them is searchable, shared or dated.

---

## 3. Goals, non-goals and principles

### 3.1 Goals

1. Let a patient find, within seconds, which approved nearby pharmacies hold a medicine.
2. Make it very easy for a pharmacy to register and keep stock fresh (one-tap toggles, CSV upload).
3. Show honest data: every stock line shows when it was last updated, and old data is flagged.
4. Let patients request delivery from a pharmacy with pay on delivery.
5. Use AI to read prescriptions and handle misspellings and brand names, always as a suggestion that a human confirms.
6. Be demo-ready, deployed and secure by Day 3.

### 3.2 Non-goals (explicitly out of scope for the MVP)

- Holding or shipping stock ourselves
- A rider app or live rider tracking
- Insurance integration
- Multi-county rollout
- Any diagnosis, dosing advice or medical advice
- Real payments (pay on delivery only; M-Pesa is a post-MVP step)

### 3.3 Product principles

1. **Search is the hero.** The home screen is a big search box and an Upload prescription button.
2. **Trust through clarity.** Status colours and "last updated" times are visible on every stock result.
3. **Fewest taps for pharmacies.** Updating stock should feel like ticking a to-do list.
4. **AI suggests, humans decide.** The patient confirms extracted lists and the pharmacist confirms substitutions.
5. **Low data friendly.** Light pages, compressed images, no heavy animation.
6. **Availability only.** We show availability and price, never medical advice.

---

## 4. Users and roles

| Role | Description | Core needs |
|---|---|---|
| **Patient** | Student or resident searching for medicine for themselves or someone else. Mostly on a phone, often on limited data. | Find stock fast, avoid wasted trips, optionally get delivery |
| **Pharmacy** | A licensed (PPB) pharmacy owner or attendant. | Free and easy listing, simple stock updates, incoming orders, more customers |
| **Admin** | A SakaMed team member. Account created manually in the database; no public admin signup. | Verify licences, approve or reject pharmacies |

### 4.1 Representative personas

- **Amina, 21, university student.** Has a prescription for an antibiotic and a tight budget. Wants to know which pharmacy has it before paying boda fare.
- **Mr. Kariuki, 38, pharmacy owner.** Loses walk-ins to shops that happen to have a product. Wants more customers without extra work or fees up front.
- **Faith, 29, SakaMed admin.** Needs to check licence numbers quickly and keep fake pharmacies out.

---

## 5. Success metrics

### 5.1 Demo and pilot metrics

| Metric | Target for the pilot and demo |
|---|---|
| Pharmacies onboarded (real, near the university) | 5 to 10, within about 5 km |
| Medicines in the seed list | About 100 |
| Seeded pharmacies for demo realism | 10 to 15 |
| Time for a pharmacy to update one item | Under 10 seconds (one tap) |
| Time for a patient to go from opening the app to seeing results | Under 15 seconds |
| Prescription extraction | Tested on at least 3 sample images including one messy one; accuracy target to be agreed after the first prompt prototype |
| Full happy path completed with fresh accounts | 2 clean runs before the demo |

### 5.2 Impact metric for the pitch

**Average trip cost saved per patient** = fare per trip × failed trips avoided.
Collect real fare figures by talking to 3 to 5 students and 3 to 5 pharmacists near the university, and quote them in the pitch.

---

## 6. Scope and prioritisation

### 6.1 Must have (the core loop)

1. Sign up and login for patient, pharmacy and admin roles
2. Pharmacy registration with status pending, approved or rejected
3. Admin approval page
4. Pharmacy stock management: add, edit, mark in stock, low or out, CSV upload
5. Patient search by medicine name, with nearby pharmacies on a list and a map
6. Pharmacy detail page: address, phone, opening hours, stock, last updated
7. Delivery request with status tracking, pay on delivery

### 6.2 Should have (AI)

8. Prescription photo to medicine list, which the patient confirms, then automatic search
9. Smart search that handles misspellings and brand vs generic names and suggests in-stock alternatives

### 6.3 Could have (cut first if behind)

- Inventory cleanup: AI maps messy medicine names in uploaded CSV files to the standard list
- Call and WhatsApp buttons (cheap; included as the replacement for in-app chat)
- Ratings and reviews
- Daraja sandbox M-Pesa payment
- SMS notifications
- In-app chat (replaced by Call and WhatsApp buttons)

**Cut order when behind:** Could have first, then simplify Should have. Never cut the core loop.

---

## 7. Functional requirements

Priority key: **M** = must, **S** = should, **C** = could.

### 7.1 Authentication and roles (owner: Backend 1)

| ID | Requirement | Priority |
|---|---|---|
| AUTH-1 | Users sign up and log in through Supabase Auth with email and password. | M |
| AUTH-2 | Every user has a profile with a role: patient, pharmacy or admin. Public signup creates patient or pharmacy only. | M |
| AUTH-3 | The frontend sends `Authorization: Bearer <token>` on every API request. The backend validates the token and checks the role (`get_current_user`, `require_role`). | M |
| AUTH-4 | `GET /me` returns the current user's id, role, name and phone. | M |
| AUTH-5 | The admin account is created manually in the database. There is no public admin signup. | M |

**Acceptance criteria**
- A request with no token or a bad token returns 401 with the standard error format.
- A patient calling a pharmacy-only or admin-only endpoint returns 403.

### 7.2 Pharmacy registration and verification (owner: Backend 2)

| ID | Requirement | Priority |
|---|---|---|
| PH-1 | A pharmacy registers with: name, PPB licence number, phone, address, map pin, opening hours, whether it offers delivery, and delivery fee. | M |
| PH-2 | A new pharmacy has status `pending` and is not visible in patient search. | M |
| PH-3 | The pharmacy sees a Pending approval screen until the admin decides. | M |
| PH-4 | The admin sees a list of pharmacies filtered by status, with licence number and details, and can approve, or reject with a required reason. | M |
| PH-5 | An approved pharmacy appears in patient search immediately. A rejected pharmacy sees the reason. | M |
| PH-6 | A pharmacy can view and edit only its own details (`GET` and `PATCH /pharmacies/me`). | M |

**Acceptance criteria**
- Registering twice with the same licence number is rejected with a clear error.
- Reject without a reason returns a validation error.
- A pharmacy cannot change its own status.

### 7.3 Stock management (owner: Backend 2)

| ID | Requirement | Priority |
|---|---|---|
| INV-1 | A pharmacy sees a searchable table of medicines with status (`in_stock`, `low`, `out`) and price. | M |
| INV-2 | A one-tap toggle changes status. Every change updates `updated_at`. | M |
| INV-3 | A pharmacy can set or edit a price per medicine. | M |
| INV-4 | CSV import: columns medicine name, status, price. Rows are matched to the medicine list using the shared `match_medicine` function. Valid rows are applied; invalid or unmatched rows are returned with per-row errors for the pharmacy to fix. | M |
| INV-5 | CSV edge cases: empty file, wrong columns, duplicate rows (last row wins, with a warning), invalid status, negative price, file over 1 MB or 1000 rows. | M |
| INV-6 | A pharmacy can only read and write its own inventory. | M |
| INV-7 | AI-assisted mapping of messy CSV medicine names, with unmatched rows shown for fixing. | C |

### 7.4 Patient search (owner: Backend 3, with Backend 4 for smart search)

| ID | Requirement | Priority |
|---|---|---|
| SRCH-1 | A patient searches by medicine name. Default map centre is Nchiru, default radius 5 km, adjustable. | M |
| SRCH-2 | Results list approved pharmacies with the medicine as `in_stock` or `low`, sorted by distance, showing distance in km, phone, delivery info, price and last updated. Pharmacies where the item is `out` are not returned. | M |
| SRCH-3 | A map toggle shows the same results on Leaflet and OpenStreetMap. | M |
| SRCH-4 | Stock older than 48 hours (configurable) is shown with a "may be outdated" warning. | M |
| SRCH-5 | Only approved pharmacies ever appear in search. | M |
| SRCH-6 | Smart search handles misspellings and maps brand names to generic names (for example Panadol to paracetamol). | S |
| SRCH-7 | If the searched medicine has no in-stock result, suggest in-stock alternatives with the same active ingredient, labelled as suggestions that the pharmacist must confirm. | S |
| SRCH-8 | "Near me" uses browser geolocation, with manual location and map pin as the fallback if permission is denied. | M |

**Acceptance criteria**
- A search for a medicine held by no approved pharmacy shows a friendly empty state, not an error.
- Distances are calculated with PostGIS, not hand-written maths.

### 7.5 Pharmacy detail (owner: Backend 3)

| ID | Requirement | Priority |
|---|---|---|
| DET-1 | The page shows name, address, phone, opening hours, delivery availability and fee, and the stock list with status, price and last updated. | M |
| DET-2 | Actions: Call, Get directions, Request delivery. WhatsApp button as a quick win. | M / C |

### 7.6 Prescription reader (owner: Backend 4)

| ID | Requirement | Priority |
|---|---|---|
| RX-1 | The patient uploads a photo. The image is compressed on the client before upload (longest side about 1600 px). | S |
| RX-2 | A consent notice is shown before upload explaining that prescriptions are health data and are shared only with the chosen pharmacy. | M (if RX is shipped) |
| RX-3 | `POST /prescriptions/extract` sends the image to a vision-capable model through the backend only. The key never reaches the browser. | S |
| RX-4 | The model returns strict JSON: for each item, the raw text, name, strength, dosage and quantity. The backend validates the JSON against a schema. | S |
| RX-5 | Each item is mapped into the seed medicine list with `match_medicine`. The model maps into our list and does not invent new names. Unmatched items are shown as such. | S |
| RX-6 | The patient reviews, edits, removes and adds items, then confirms. Nothing is ever auto-ordered. | S |
| RX-7 | After confirming, the app searches for all items and ranks pharmacies by how many items they hold, then by distance. | S |
| RX-8 | On any failure (timeout, bad JSON, provider error) the endpoint returns the `ai_unavailable` error and the UI falls back to manual entry. | S |
| RX-9 | Prescription images are stored in private storage and are visible only to the patient and the receiving pharmacy. | M |

### 7.7 Delivery orders (owner: Backend 3)

| ID | Requirement | Priority |
|---|---|---|
| ORD-1 | A patient creates an order with a pharmacy, items and quantities, delivery address, phone, optional map pin, and optional notes. Payment is on delivery. | M |
| ORD-2 | Only approved pharmacies that offer delivery can receive orders. Items must be `in_stock` or `low` at order time. | M |
| ORD-3 | Prescription-only medicines require an attached prescription photo, and the pharmacist confirms before delivery. | M |
| ORD-4 | Order total = sum of item prices at order time + the pharmacy's delivery fee. Prices are captured at order time so later stock edits do not change past orders. | M |
| ORD-5 | Statuses: `requested`, `accepted`, `out_for_delivery`, `delivered`, `rejected`, `cancelled`. | M |
| ORD-6 | Allowed moves only: requested to accepted or rejected; accepted to out_for_delivery; out_for_delivery to delivered; requested to cancelled (patient only). Anything else returns an error. | M |
| ORD-7 | A patient sees only their own orders. A pharmacy sees only orders addressed to it. | M |
| ORD-8 | Patients see a tracking view with the current status and a "My orders" list. Pharmacies see incoming orders with accept, reject and status update actions. | M |
| ORD-9 | A pharmacy can substitute an item only with the patient's confirmation; substitutions are always suggestions. | S |

### 7.8 Admin (owner: Backend 2)

| ID | Requirement | Priority |
|---|---|---|
| ADM-1 | One page listing pending pharmacies with details and licence number, with Approve and Reject (reason required). | M |
| ADM-2 | The admin can view approved and rejected lists. | S |

### 7.9 Platform and AI plumbing (owner: Backend 4)

| ID | Requirement | Priority |
|---|---|---|
| PLAT-1 | FastAPI skeleton deployed in the first two hours, with the `/docs` page live and every endpoint available as a stub. | M |
| PLAT-2 | `GET /health` returns service status. | M |
| PLAT-3 | A medicine aliases table or column maps brand names to generics. | S |
| PLAT-4 | A single shared `match_medicine` function is used by search, CSV import and the prescription reader. | M |
| PLAT-5 | Deployment checks, a backup demo recording and pitch slides on Day 3. | M |

---

## 8. Business rules (summary)

1. Only approved pharmacies appear in search.
2. A pharmacy can only see and edit its own stock and orders.
3. Prescription-only medicines are flagged. Delivering them requires a prescription photo and pharmacist confirmation.
4. Stock older than 48 hours shows a "may be outdated" warning.
5. AI output is always a suggestion. The patient confirms extracted lists and the pharmacist confirms substitutions.
6. SakaMed shows availability and price only. It gives no dosing advice and no diagnosis anywhere in the app.
7. Admin accounts are created manually. There is no public admin signup.

---

## 9. User flows

### 9.1 Patient: search
Home, type a medicine, results list (map toggle), tap a pharmacy, see stock and contact options, then Call, Get directions or Request delivery.

### 9.2 Patient: prescription
Home, Upload prescription photo, consent notice, AI extracts medicines, patient reviews and edits the list, searches, sees pharmacies ranked by how many items they hold, then orders.

### 9.3 Patient: delivery
Choose pharmacy and items, enter delivery address and phone (map pin optional), submit. Status moves through Requested, Accepted, Out for delivery, Delivered (or Rejected, or Cancelled).

### 9.4 Pharmacy
Register (status pending), wait for approval, then manage stock with one-tap toggles and CSV upload, then handle incoming orders: accept or reject, update status through delivery.

### 9.5 Admin
Open the pending list, check the licence number against the PPB register, approve, or reject with a reason.

---

## 10. Screens (12)

**Patient:** 1. Landing and search (search box, Upload prescription, Near me) 2. Results (list and map toggle, distance, status, last updated) 3. Pharmacy detail 4. Prescription upload and confirm list 5. Delivery request form and summary 6. Order tracking and My orders 7. Sign up and login

**Pharmacy:** 8. Registration form and Pending approval screen 9. Dashboard (today's orders, stock alerts) 10. Inventory table with toggles, price and CSV upload 11. Incoming orders with accept, reject and status update

**Admin:** 12. Pending pharmacies list with approve and reject

### 10.1 Design requirements

| Element | Decision |
|---|---|
| Layout | Mobile first, designed at 360 px wide and scaled up |
| Primary colour | Medical teal or green (for example `#0F766E`) |
| Accent | A warm accent for primary buttons and highlights |
| Status colours | In stock green, Low amber, Out red. Always paired with a text label |
| Typeface | Inter or system font, 16 px minimum body text |
| Components | React, Vite, Tailwind CSS and shadcn/ui. Rounded cards, tap targets of at least 44 px |
| Logo | Simple "SakaMed" wordmark with a pill or location pin icon |
| Process | Low-fidelity wireframes for all 12 screens, then straight to Tailwind components. No high-fidelity mockups |

Every screen needs loading, empty and error states.

---

## 11. Non-functional requirements

### 11.1 Performance and reliability
- Nearby search responds in under 1.5 seconds at p95 with the seed data.
- Pages are light and usable on slow mobile data; images are compressed before upload.
- The app works on current Chrome on Android and Safari on iOS, tested on real phones.
- The AI path must fail gracefully: `ai_unavailable` triggers manual entry.

### 11.2 Security
- Managed auth through Supabase; no custom auth.
- Row Level Security on every table as defence in depth, plus role checks in the backend.
- Security tests prove a pharmacy cannot edit another pharmacy's stock or read another's orders, and a patient cannot read someone else's order or prescription.
- Secrets live in environment variables only, never in the repo. The Claude API key stays on the backend host.
- All input is validated; CORS is restricted to the frontend origin; HTTPS everywhere.
- Rate limit the AI endpoints per user to control abuse and cost.
- Prescription images are served through short-lived signed URLs.

### 11.3 Privacy and compliance
- Prescriptions are health data under the Kenya Data Protection Act. Show a short consent notice at upload, keep images private, share them only with the chosen pharmacy, and collect only what is needed.
- Pharmacies are licensed by the Pharmacy and Poisons Board (PPB). The licence number is captured at registration and the admin checks it before approval.
- Clear disclaimers: SakaMed shows availability only, is not medical advice, and the pharmacist makes the final call on dispensing and substitution.

### 11.4 Accessibility and language
- Large text and tap targets; colour is never the only signal.
- English first. Simple Swahili labels on key buttons if time allows.

---

## 12. Data model

| Table | Key fields |
|---|---|
| `profiles` | id, role (patient, pharmacy, admin), full_name, phone |
| `pharmacies` | id, owner_id, name, ppb_license_no, phone, address, location (PostGIS point), opening_hours, status (pending, approved, rejected), rejection_reason, offers_delivery, delivery_fee |
| `medicines` | id, generic_name, brand_names (array), strength, form, requires_prescription |
| `inventory` | id, pharmacy_id, medicine_id, status (in_stock, low, out), price, updated_at |
| `orders` | id, patient_id, pharmacy_id, status, delivery_address, delivery_location, patient_phone, prescription_image_url, notes, created_at |
| `order_items` | id, order_id, medicine_id, quantity, price_at_order |

Notes
- `price_at_order` is an additive field so past orders keep the price the patient saw.
- Database changes go through Backend 1 only, as migration files.
- A reset-and-reseed script restores demo data at any time.

### 12.1 Row Level Security rules
- Patients read approved pharmacies and their inventory, and only their own orders.
- Pharmacies write only their own inventory and see only orders addressed to them.
- Admin can update pharmacy status.
- Prescription images are private to the patient and the receiving pharmacy.

---

## 13. API contract (v1)

The live contract is the `/docs` page of the deployed backend. Base path `/api/v1`. IDs are UUIDs, times are ISO 8601 UTC, distances are in km.

### 13.1 Endpoints

| Area | Endpoint | Owner |
|---|---|---|
| Account | `GET /me` | Backend 1 |
| Pharmacy | `POST /pharmacies`, `GET /pharmacies/me`, `PATCH /pharmacies/me` | Backend 2 |
| Admin | `GET /admin/pharmacies?status=`, `PATCH /admin/pharmacies/{id}` | Backend 2 |
| Stock | `GET /inventory`, `PUT /inventory/{medicine_id}`, `POST /inventory/import` | Backend 2 |
| Patient search | `GET /pharmacies/nearby?medicine=&lat=&lng=&radius=`, `GET /pharmacies/{id}` | Backend 3 |
| Orders | `POST /orders`, `GET /orders`, `GET /orders/{id}`, `PATCH /orders/{id}/status` | Backend 3 |
| AI and search | `GET /medicines/search?q=`, `POST /prescriptions/extract` | Backend 4 |
| Health | `GET /health` | Backend 4 |

### 13.2 Fixed values
- Stock: `in_stock`, `low`, `out`
- Pharmacy: `pending`, `approved`, `rejected`
- Order: `requested`, `accepted`, `out_for_delivery`, `delivered`, `rejected`, `cancelled`

### 13.3 Error format (same everywhere)

```json
{"error": {"code": "not_found", "message": "Pharmacy not found"}}
```

Suggested codes: `unauthorized`, `forbidden`, `not_found`, `validation_error`, `conflict`, `invalid_status_transition`, `ai_unavailable`, `rate_limited`.

### 13.4 Example: nearby search response

```json
{
  "pharmacies": [
    {
      "id": "b1f0...",
      "name": "Sample Pharmacy",
      "distance_km": 1.2,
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

### 13.5 Example: prescription extract response (suggested shape)

```json
{
  "items": [
    {
      "raw_text": "Amox 500mg 1 tds x 5/7",
      "medicine_id": "a2c4...",
      "name": "Amoxicillin 500mg",
      "dosage": "1 tablet three times daily for 5 days",
      "quantity": 15,
      "matched": true
    },
    {
      "raw_text": "illegible",
      "medicine_id": null,
      "name": null,
      "matched": false
    }
  ]
}
```

### 13.6 Contract rules
- Contract first, code second: every endpoint returns sample data (a stub) before its real logic exists.
- Adding a field is fine; announce it in the team chat.
- Renaming, removing or retyping a field needs the Frontend Lead's OK and a same-hour contract update.
- An endpoint is **done** when it shows in `/docs`, checks token and role, validates input, has a tested sample request, the stub is replaced, and the Frontend Lead confirmed it on screen.

---

## 14. Architecture and tech stack

```
Frontend (React + Vite + Tailwind)
  |-- Login ------------------> Supabase Auth (returns a token)
  |-- Every request + token --> FastAPI backend (/api/v1/...)
        |-- checks token and role
        |-- reads and writes Supabase (Postgres + PostGIS, Storage)
        |-- calls the Claude API (AI endpoints only)
```

**One door:** the frontend talks only to the FastAPI backend (plus Supabase for login), never to database tables directly.

| Layer | Choice | Why |
|---|---|---|
| Frontend | React, Vite, Tailwind CSS, shadcn/ui | Fast to build, consistent mobile-first UI |
| Auth, database, storage | Supabase (Postgres, Auth, Storage, RLS) | One managed service; no custom auth; security rules built in |
| Geospatial | PostGIS | "Nearby" is the core feature, so it must be accurate |
| Custom API | FastAPI (Python) | Hosts AI endpoints, CSV import and order logic; keeps secrets server-side |
| Maps | Leaflet and OpenStreetMap | Free, no billing, works well on mobile |
| AI | Claude API (vision, JSON output) | Reads handwritten and printed prescriptions |
| Hosting | Vercel (frontend), Render or Railway (FastAPI), Supabase (data) | Free tiers, deploy from GitHub |

### 14.1 Frontend configuration
The backend URL lives in one environment variable (for example `VITE_API_URL`).

### 14.2 Why these choices (for the pitch)
- **Not our own auth:** security and time; managed auth is safer and saves a day.
- **PostGIS:** correct and fast distance queries.
- **A separate small API:** keeps the AI key private and business logic out of the browser.
- **Pay on delivery:** removes payment risk from the MVP; mobile money is the first post-MVP step.

---

## 15. AI requirements

| Feature | Behaviour | Safety rule |
|---|---|---|
| Prescription reader | A vision-capable model returns structured JSON (name, strength, dosage, quantity). Items are matched to our medicine list. | The patient always confirms or edits the list. Never auto-order. |
| Smart search | Normalises misspellings and maps brand to generic (Panadol to paracetamol). Suggests in-stock alternatives with the same active ingredient. | Alternatives are labelled suggestions. The pharmacist confirms any substitution. |
| Inventory cleanup (stretch) | Maps messy CSV medicine names to the standard list. | Unmatched rows are shown for the pharmacy to fix. |

Engineering rules
- All AI calls go through the backend. The API key never reaches the browser.
- Request strict JSON, validate it against a schema, and reject anything that does not match.
- The seed medicine list is the source of truth. The model maps into it; it does not invent names.
- Set a timeout. On failure return `ai_unavailable` and let the UI fall back to manual entry.
- Keep a prompt test set of at least 3 images (clean printed, handwritten, messy) and re-run it after each prompt change.
- Rate limit per user.
- Roadmap only: stock-out prediction and demand insights (needs historical data).

---

## 16. Business model

| Stream | How it works | When |
|---|---|---|
| Free listing | Pharmacies list for free to remove the barrier to joining | MVP |
| Delivery commission | About 5 to 10% on delivery orders placed through SakaMed, so we earn when we create value | Pitch only for MVP |
| Delivery fee | Paid by the patient, shared between the pharmacy and rider | Pitch only for MVP |
| Premium pharmacy tier | Featured placement, low-stock alerts, search analytics | Later |
| Anonymised demand insights | For distributors, handled with strong privacy care | Later |

For the MVP none of this needs code: show it in the pitch and use pay on delivery in the app.

**Illustrative unit economics (example only; validate with pharmacists):** on a basket of KES 600 and a 7.5% commission, SakaMed earns about KES 45 per delivered order. Test what baskets and delivery volumes pilot pharmacies actually see before presenting any numbers as facts.

**Why it works without anyone's permission:** SakaMed needs no hospital, insurer or distributor. It only needs pharmacies, who benefit directly from more customers, and the manual pilot onboarding removes the cold-start problem for the demo.

---

## 17. Pilot plan: Nchiru and the university

1. Day 1 to 2: visit or phone 5 to 10 pharmacies within about 5 km of the university and register them. Capture real licence numbers, phones, hours and delivery details.
2. Seed about 100 common medicines (for example amoxicillin, paracetamol, metformin, amlodipine, ORS and common antimalarials) and 10 to 15 pharmacies so search results feel real.
3. Interview 3 to 5 pharmacists and a few students for quotes and fare figures.
4. Default the map centre to Nchiru and the radius to 5 km.
5. Prepare one patient, one pharmacy and one admin demo account.
6. Expansion to other areas is a roadmap item, not an MVP feature.

---

## 18. Milestones and checkpoints

| When | Checkpoint | What must work |
|---|---|---|
| Day 1, hour 1 | Contract agreement (all five) | Endpoints, fixed values and sample shapes agreed |
| Day 1, first 2 hours | Skeleton | FastAPI deployed with `/docs`; every owner adds stubs |
| Day 1, midday | C1: Foundations | Database ready, skeleton deployed, stubs live, login and `/me` work |
| Day 1, evening | C2: Milestone 1 | Pharmacy registers, admin approves, patient finds it through real nearby search |
| Day 2, midday | C3: Core complete | Stock, CSV import and orders are real. All non-AI screens use the real backend |
| Day 2, evening | C4: Milestone 2 | AI prescription flow works. Full path: photo, search, order, accept |
| Day 3, morning | Bug fixing | Polish, empty and error states, test on real phones |
| Day 3, afternoon start | Feature freeze | Bug fixes only. Rehearse the demo twice |
| Day 3, afternoon | Milestone 3 | Deployed, demo-ready, backup screen recording saved |

### 18.1 Ownership and lanes

| Person | Lane | Owns |
|---|---|---|
| Backend 1 | Data and Security | Supabase database, PostGIS, login roles, security rules, seed data, migrations |
| Backend 2 | Pharmacy and Inventory | Registration, admin approval, stock management, CSV import |
| Backend 3 | Search and Orders | Nearby search, pharmacy details, delivery orders and statuses |
| Backend 4 | AI and Platform | Prescription reader, smart search, FastAPI skeleton, deployment, API docs, pitch |
| Frontend Lead | Whole frontend | All 12 screens, login flow, calling the API, UI polish |

From Day 2 afternoon, backend members who finish early take small screens or fixes from the Frontend Lead.

### 18.2 How the frontend never waits
1. Hour 1: all five agree on endpoints, fixed values and sample shapes.
2. First 2 hours: Backend 4 deploys the skeleton and each owner adds stubs.
3. As each endpoint becomes real, its owner swaps the stub for real logic without changing the response shape and announces it.
4. The Frontend Lead switches that screen to live data the same day and confirms it.

### 18.3 Working agreements
- One owner per router file (`auth`, `pharmacies`, `inventory`, `search`, `orders`, `ai`); Backend 4 owns `main.py`.
- Feature branch, pull request into `main`, one quick review (10 minutes). `main` must always run.
- Bug report format: endpoint, request sent, response received, response expected. The owner replies within 30 minutes.
- Raise blockers within 30 minutes.
- 10-minute stand-up each morning and a 15-minute integration check each evening.
- Definition of done: works on a phone, handles empty and error states, merged to `main`.

---

## 19. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Not enough pharmacies sign up (empty app) | Onboard 5 to 10 pharmacies ourselves on Day 1 and 2 and seed realistic data |
| Stock data goes stale | One-tap toggles, CSV upload, visible last updated time, outdated warning |
| AI misreads a prescription | Patient confirms the list, pharmacist confirms before dispensing, manual fallback |
| AI fails in the demo | `ai_unavailable` fallback and a backup screen recording |
| Backend 1 is the Day 1 bottleneck | Stubs let everyone else work in parallel |
| One person builds 12 screens | Backend members take small screens from Day 2 afternoon |
| Shared database gets damaged | Only Backend 1 changes tables; the reseed script restores demo data |
| Wrong or unsafe medicine information | Show only availability and price. No dosing advice or diagnosis |
| Fake or unlicensed pharmacies | Capture the PPB licence number; admin verifies before approval |
| Scope creep | Feature freeze, cut list, daily check |
| Demo failure | Test on real devices and slow data; keep a recording |

---

## 20. Optional score boosters (only after the core loop is solid)

These are stretch items that strengthen the security and safety story without adding dependencies.

1. **Security proof.** A short automated test suite and a slide showing that cross-pharmacy and cross-patient access fails.
2. **Audit trail.** Log who changed pharmacy status and order status, and when.
3. **Consent record.** Store the patient's consent timestamp for each prescription upload.
4. **Urgent need mode.** A visible "I need this urgently" toggle on search that sorts by distance and open now, and shows a call button first.

---

## 21. Open questions

1. Final STALE threshold: keep 48 hours or tune after talking to pharmacists?
2. How long do we keep prescription images after an order is completed? (Propose a short retention period and a deletion on request.)
3. Is the Daraja sandbox worth attempting if Day 3 is calm, or do we stay with pay on delivery?
4. Which real pharmacies near the university are onboarded, and who contacts each one?
5. What accuracy target do we set for the prescription reader after the first prompt prototype?

---

## 22. Demo script (3 minutes)

1. **The problem (20 s):** a patient with a prescription and a failed trip story.
2. **Pharmacy side (40 s):** register a new pharmacy, admin approves it, pharmacy adds stock with a toggle and a CSV upload.
3. **Patient side (60 s):** upload a prescription photo, confirm the AI list, see nearby pharmacies with stock on the map.
4. **Delivery (40 s):** request delivery, pharmacy accepts it, status updates to Delivered.
5. **Close (20 s):** business model, Nchiru pilot results, and next steps.

---

## 23. Pre-presentation checklist

- [ ] Deployed on public URLs and working on a real phone
- [ ] Admin, pharmacy and patient demo accounts ready
- [ ] Seed data loaded and map centred on Nchiru
- [ ] AI prescription flow tested with 3 sample images, including a messy one
- [ ] Disclaimers and consent notice visible
- [ ] Backup screen recording saved
- [ ] Pitch slides (under 8) and demo script rehearsed twice

---

## 24. Post-MVP roadmap

M-Pesa payments, in-app chat, ratings, SMS alerts, more areas, stock-out prediction, and partnerships with distributors.