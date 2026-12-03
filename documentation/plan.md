# SakaMed Backend Plan

How the four backend and AI engineers split the work, hand off to each other, and keep the frontend unblocked over 3 days.

**Stack:** FastAPI (Python), Supabase (Postgres, PostGIS, Auth, Storage, RLS), Claude API for AI endpoints
**Base path:** `/api/v1`
**Source of truth for the contract:** the `/docs` page of the deployed backend (see `prd.md` section 13 for the full table)

---

## 1. The idea in one page

1. **Stubs first, logic second.** Every endpoint exists and returns sample data in the first 2 hours. The frontend builds against stubs and never waits.
2. **One owner per file.** Each router file has exactly one owner, so merge conflicts stay rare.
3. **One shared foundation.** Everyone depends on the same few helpers (`get_current_user`, `require_role`, `match_medicine`, the DB client). Those are built first and by one person.
4. **Same shape every time.** Swapping a stub for real logic never changes the response shape. Changing a shape needs the Frontend Lead's OK.
5. **Checkpoints, not hopes.** Four gates (C1 to C4) tell us if we are on track. If a gate is missed, we cut from the Could list, never from the core loop.

---

## 2. Who owns what

| Person | Lane | Router file(s) | Also owns |
|---|---|---|---|
| **Backend 1** | Data and Security | `auth.py` | Supabase project, all migrations, PostGIS, RLS, roles, seed data, reseed script, `get_current_user`, `require_role` |
| **Backend 2** | Pharmacy and Inventory | `pharmacies.py` (register, me, admin approval), `inventory.py` | CSV import, real pharmacy onboarding, admin account |
| **Backend 3** | Search and Orders | `search.py` (nearby, detail), `orders.py` | Nearby query use, order rules, status transitions |
| **Backend 4** | AI and Platform | `ai.py`, `main.py` | FastAPI skeleton, deployment, `/docs`, medicine aliases, `match_medicine`, prescription reader, smart search, backup demo recording, pitch slides |

**Frontend buddy system:** each backend engineer is the first contact for the Frontend Lead on their screens.

| Engineer | Frontend screens they back up |
|---|---|
| Backend 1 | Login and signup |
| Backend 2 | Pharmacy registration, stock table, admin page |
| Backend 3 | Results and map, pharmacy page, delivery request, order tracking |
| Backend 4 | Prescription upload, search suggestions |

**Hard rule:** database changes go through Backend 1 only, as migration files. Nobody edits tables by hand in the Supabase dashboard.

---

## 3. Dependency map (what blocks what)

```
Backend 1: Supabase + tables + roles + helpers
      |
      |---> Backend 4: skeleton deployed (can start in parallel with stubs)
      |
      |---> Backend 2: pharmacy + inventory real logic (needs tables)
      |         |
      |         |---> Backend 3: nearby search real logic (needs approved pharmacies + inventory)
      |         |
      |         |---> Backend 3: orders (needs pharmacies + inventory + medicines)
      |
      |---> Backend 4: match_medicine (needs medicines + aliases)
                |
                |---> Backend 2: CSV import (uses match_medicine)
                |---> Backend 4: smart search + prescription reader
                |---> Backend 3: order item validation (optional use)
```

What this means in practice:

- **Hour 0 to 2:** only Backend 1 and Backend 4 are on the critical path. Backend 2 and 3 write stubs and test them against the skeleton.
- **`match_medicine` is a shared dependency.** Backend 4 delivers a first working version (exact and alias match) on Day 1 so Backend 2 can use it for CSV import. Fuzzy matching improves later without changing the function signature.
- **Real search needs real data.** Backend 3 cannot test nearby search properly until Backend 1's seed data and Backend 2's approval flow exist, so Backend 1 seeds pharmacies directly in the database for the first test.

### Shared interfaces (agree in hour 1, then freeze)

| Interface | Owner | Signature or shape |
|---|---|---|
| `get_current_user` | Backend 1 | FastAPI dependency returning `{id, role, full_name, phone}` from the Supabase JWT |
| `require_role(*roles)` | Backend 1 | Dependency that raises 403 with the standard error if the role is not allowed |
| DB client | Backend 1 | One module (`db.py`) that every router imports; no router creates its own client |
| `match_medicine(text) -> {medicine_id, name, matched, score}` | Backend 4 | Used by smart search, CSV import and the prescription reader |
| Standard error | Backend 4 | `{"error": {"code": "...", "message": "..."}}` via one exception handler in `main.py` |
| `nearby_pharmacies(medicine_id, lat, lng, radius_km)` | Backend 1 writes SQL function, Backend 3 calls it | Returns approved pharmacies with stock, ordered by distance |

---

## 4. Repo layout

```
.github/
  workflows/
    ci.yml               # Ruff lint/format + Pytest checks on PRs to dev/main

backend/
  main.py                # Backend 4: app creation, routers, error handler, CORS
  pyproject.toml         # Ruff + Pytest config
  requirements.txt
  .env.example
  core/
    config.py            # env vars only, no secrets in code
    db.py                # Backend 1: single DB client
    security.py          # Backend 1: get_current_user, require_role
    errors.py            # Backend 4: error classes and handler
  routers/
    auth.py              # Backend 1  (GET /me)
    pharmacies.py        # Backend 2  (POST /pharmacies, GET/PATCH /pharmacies/me, /admin/pharmacies*)
    inventory.py         # Backend 2
    search.py            # Backend 3  (nearby, pharmacy detail)
    orders.py            # Backend 3
    ai.py                # Backend 4  (medicines/search, prescriptions/extract, health)
  services/
    medicine_matcher.py  # Backend 4: match_medicine, alias logic
    csv_importer.py      # Backend 2
    order_rules.py       # Backend 3: order rules, allowed status moves
    prescription_reader.py # Backend 4: prompt, JSON validation
  schemas/               # Pydantic models, one file per area, owner = router owner
  tests/
    test_health.py       # Backend 4
    test_security.py     # Backend 1
    test_inventory.py    # Backend 2
    test_orders.py       # Backend 3
    test_ai.py           # Backend 4

supabase/
  migrations/            # Backend 1 only
  seed/                  # Backend 1: seed CSVs and reset/reseed script

Readme.md
```

Environment variables (never committed): `ENV`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `DATABASE_URL`, `SUPABASE_STORAGE_BUCKET`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `ALLOWED_ORIGINS`, `MAX_UPLOAD_MB` (default `5`), `DEFAULT_SEARCH_RADIUS_KM` (default `5`), `STALE_AFTER_HOURS` (default `48`). The Claude key and the service role key live on the backend host only.

---

## 5. Day-by-day plan

### Day 1: Foundations and Milestone 1

**Goal:** database ready, skeleton deployed, stubs live, login works, and a pharmacy can register, get approved, and be found by a real nearby search.

#### Hour 1: all five people together

- Walk through `prd.md` section 13 and agree: endpoints, fixed values, sample shapes, error format.
- Confirm `PUT /inventory/{medicine_id}` and the order status moves.
- Agree on branch names, PR rules, and the team chat channel.
- Frontend Lead confirms the backend URL variable (`VITE_API_URL`).

#### Hours 1 to 3: critical path

| Engineer | Tasks | Done when |
|---|---|---|
| **Backend 1** | Create the Supabase project. Enable PostGIS. Write migration 001 with `profiles`, `pharmacies`, `medicines`, `inventory`, `orders`, `order_items`. Add `location` as a PostGIS point with a spatial index. Set up auth roles. Build `get_current_user` and `require_role`. Ship `GET /me`. | Tables exist, a test user logs in, `GET /me` returns the role |
| **Backend 4** | Create the FastAPI project, `main.py`, config, error handler, CORS. Deploy to Render or Railway. Publish `/docs` and `GET /health`. Share the deployed URL. | Skeleton URL is live and the frontend can call `/health` |
| **Backend 2** | Write stubs for `POST /pharmacies`, `GET and PATCH /pharmacies/me`, `GET /admin/pharmacies`, `PATCH /admin/pharmacies/{id}`, `GET /inventory`, `PUT /inventory/{medicine_id}`, `POST /inventory/import`. Return sample data in the final shapes. | Stubs show in `/docs` |
| **Backend 3** | Write stubs for `GET /pharmacies/nearby`, `GET /pharmacies/{id}`, `POST /orders`, `GET /orders`, `GET /orders/{id}`, `PATCH /orders/{id}/status`. Use the sample nearby response from the contract. | Stubs show in `/docs` |

**Backend 4 also, in parallel:** write stubs for `GET /medicines/search` and `POST /prescriptions/extract`.

#### C1: Foundations (Day 1, midday)

- [ ] Database ready with all tables
- [ ] Skeleton deployed, `/docs` page live
- [ ] All stubs live
- [ ] Login works and `GET /me` returns the right role

If C1 slips: Backend 4 helps Backend 1 with the seed CSVs; Backend 2 and 3 keep going on stubs. Do not move on to real logic until login and `/me` work.

#### Hours 3 to 8: real logic for Milestone 1

| Engineer | Tasks | Done when |
|---|---|---|
| **Backend 1** | Seed about 100 medicines and 10 to 15 pharmacies and demo accounts (one patient, one pharmacy, one admin). Write the `nearby_pharmacies` SQL function with `ST_DWithin` and `ST_Distance`. Add a trigram index on medicine names for fuzzy search. | Function returns correct distances for known coordinates |
| **Backend 2** | Make `POST /pharmacies` real (status `pending`, licence number unique). Make `GET and PATCH /pharmacies/me` real. Make the admin list and approve or reject real, with required reason on reject. | A pharmacy registers, the admin approves, status changes |
| **Backend 3** | Make `GET /pharmacies/nearby` real using Backend 1's function. Make `GET /pharmacies/{id}` real with stock, price and `updated_at`. | Seeded approved pharmacies come back sorted by distance |
| **Backend 4** | First version of `match_medicine`: exact match plus alias match against the medicines table. Add the medicine aliases (brand to generic). Prototype the prescription prompt on 3 sample images. | `match_medicine("Panadol")` returns paracetamol |

**Each engineer posts in the team chat the moment an endpoint turns from stub to real.** The Frontend Lead switches that screen to live data the same day.

#### C2: Milestone 1 (Day 1, evening)

- [ ] A pharmacy registers
- [ ] The admin approves it
- [ ] A patient finds it through real nearby search

**Evening integration check (15 minutes):** run the Milestone 1 path together, with fresh accounts, on the deployed URL.

---

### Day 2: Complete the features

**Goal:** stock, CSV import and orders are real by midday; the AI flow works by evening.

#### Morning (up to C3)

| Engineer | Tasks | Done when |
|---|---|---|
| **Backend 1** | Turn on Row Level Security on every table. Write security tests: a pharmacy cannot edit another's stock, a patient cannot read another's order, a pharmacy cannot read another's orders, prescriptions are private. | All security tests pass |
| **Backend 2** | Real `GET /inventory` and `PUT /inventory/{medicine_id}` (updates `updated_at` every time). Real `POST /inventory/import` using `match_medicine`, with per-row errors. Start onboarding 3 to 5 real pharmacies near the university. | Toggle updates the row and timestamp; a CSV with one bad row applies the good rows and reports the bad one |
| **Backend 3** | Real `POST /orders` (validates approved pharmacy, delivery offered, items in stock, prescription rule, captures `price_at_order`). Real `GET /orders` and `GET /orders/{id}` with role-based visibility. | A patient creates an order and sees only their own |
| **Backend 4** | Real `GET /medicines/search` (typos, brand to generic, same-ingredient alternatives). Start `POST /prescriptions/extract`: call the model, require strict JSON, validate it, map to the medicine list. | Search for "pandol" finds paracetamol; extract returns validated JSON for one sample image |

#### C3: Core complete (Day 2, midday)

- [ ] Stock updates work end to end
- [ ] CSV import works with per-row errors
- [ ] Orders can be created and listed
- [ ] **All non-AI screens run on the real backend**

If C3 slips, cut in this order: CSV AI cleanup, ratings, SMS, WhatsApp button polish. Never cut stock, orders or search.

#### Afternoon

| Engineer | Tasks | Done when |
|---|---|---|
| **Backend 1** | Finish the RLS review against the PRD rules. Help the team: take over the real-pharmacy onboarding visit and phone calls from Backend 2, or take small frontend screens (the Frontend Lead decides). | Security checklist complete |
| **Backend 2** | CSV and duplicate edge cases (empty file, wrong columns, duplicates, negative price, over 1 MB). Create the admin account manually in the database. | Edge cases return clear errors |
| **Backend 3** | `PATCH /orders/{id}/status` with allowed moves only. Rules for prescription-only items. Order list filters for the pharmacy view. | Illegal moves return `invalid_status_transition` |
| **Backend 4** | Prescription extract endpoint complete with the `ai_unavailable` fallback and a timeout. Per-user rate limit on AI endpoints. Prescription images saved to private storage. | Extract on 3 images, including a messy one; forced failure returns `ai_unavailable` |

#### C4: Milestone 2 (Day 2, evening)

- [ ] Full path works: photo, search, order, accept
- [ ] Fallback works when AI fails

**Evening integration check:** run the full happy path twice with fresh accounts.

---

### Day 3: Polish, test, present

**Morning: bug fixing and hardening**

| Engineer | Tasks |
|---|---|
| **Backend 1** | Reset-and-reseed script tested end to end. Final security check against the checklist in section 9. |
| **Backend 2** | CSV and duplicate edge cases finished. Confirm the admin account works. Confirm 3 to 5 real pharmacies are registered and approved. |
| **Backend 3** | Test the full order flow with fresh accounts. Confirm every illegal status move fails properly. |
| **Backend 4** | Deployment checks (env vars, CORS, cold start). Record the backup demo video. Finish the pitch slides. |

**Midday:** everyone tests on real phones and slow data. Run the full demo twice.

**Afternoon start: feature freeze.** Bug fixes only. Rehearse the demo twice. Reseed the database right before presenting.

---

## 6. Endpoint tracker

Update this table in the team chat as endpoints turn real.

| Endpoint | Owner | Stub | Real | RLS and role check | Tested | Frontend confirmed |
|---|---|---|---|---|---|---|
| `GET /me` | B1 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `POST /pharmacies` | B2 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `GET /pharmacies/me` | B2 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `PATCH /pharmacies/me` | B2 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `GET /admin/pharmacies` | B2 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `PATCH /admin/pharmacies/{id}` | B2 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `GET /inventory` | B2 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `PUT /inventory/{medicine_id}` | B2 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `POST /inventory/import` | B2 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `GET /pharmacies/nearby` | B3 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `GET /pharmacies/{id}` | B3 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `POST /orders` | B3 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `GET /orders` | B3 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `GET /orders/{id}` | B3 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `PATCH /orders/{id}/status` | B3 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `GET /medicines/search` | B4 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `POST /prescriptions/extract` | B4 | [ ] | [ ] | [ ] | [ ] | [ ] |
| `GET /health` | B4 | [ ] | [ ] | n/a | [ ] | n/a |

**An endpoint is done only when:** it shows in `/docs`, checks token and role, validates input, has a tested sample request, the stub is replaced, and the Frontend Lead confirmed it on screen.

---

## 7. Balancing the load

Based on the plan above, the load is uneven. Here is how to even it out.

| Pressure point | Why | Fix |
|---|---|---|
| **Backend 1 on Day 1** | Everything waits on the database and auth | Stubs let others work. Backend 4 helps with seed CSVs if C1 slips. |
| **Backend 1 on Day 2 afternoon and Day 3** | Lightest lane after RLS | Backend 1 takes real-pharmacy onboarding, small frontend screens, and test-data preparation. |
| **Backend 4 across all three days** | Skeleton, deployment, aliases, `match_medicine`, AI endpoints, backup recording, pitch slides | Backend 1 drafts the pitch slides' security and data sections. Backend 2 owns the demo accounts and demo script run-throughs. |
| **Backend 2 on Day 2** | Stock, CSV import and real onboarding at once | Backend 1 takes the onboarding visits. Backend 2 focuses on code. |
| **Backend 3 on Day 2** | Orders and status moves are the most rule-heavy logic | If behind at C3, Backend 2 takes `GET /orders` and `GET /orders/{id}` (read paths) while Backend 3 finishes create and status. |

**Helping rule:** if you finish early, ask the team chat before starting anything new. In this order: (1) unblock a teammate, (2) take a stuck endpoint, (3) take a small screen from the Frontend Lead, (4) write tests.

**Pairing suggestions**
- Backend 1 and Backend 3 pair for 30 minutes on the `nearby_pharmacies` SQL function.
- Backend 2 and Backend 4 pair for 30 minutes on `match_medicine` use inside CSV import.
- Backend 3 and Backend 1 pair on the RLS rules for orders.

---

## 8. Business rules to implement (quick reference)

1. Only approved pharmacies appear in search.
2. A pharmacy sees and edits only its own stock and orders.
3. Prescription-only medicines need a prescription photo and pharmacist confirmation for delivery.
4. Stock older than 48 hours (`STALE_AFTER_HOURS`) is flagged as possibly outdated.
5. Allowed order moves: requested to accepted or rejected; accepted to out_for_delivery; out_for_delivery to delivered; requested to cancelled (patient only). Everything else returns `invalid_status_transition`.
6. Order total = item prices at order time plus the delivery fee. Store `price_at_order`.
7. AI output is a suggestion. Never auto-order. Validate model JSON against a schema.
8. No public admin signup. The admin account is created manually.
9. No dosing advice or diagnosis anywhere in the API responses.

---

## 9. Security checklist (Backend 1 owns the final sign-off)

- [ ] RLS enabled on every table
- [ ] Patient cannot read another patient's orders
- [ ] Pharmacy cannot read or edit another pharmacy's inventory or orders
- [ ] Pharmacy cannot change its own status
- [ ] Patient cannot call admin or pharmacy endpoints (403)
- [ ] No token or a bad token returns 401
- [ ] Prescription images are private and served by short-lived signed URLs
- [ ] No secrets in the repo; `.env.example` only
- [ ] The Claude key and Supabase service role key exist only on the backend host
- [ ] CORS limited to the frontend origin
- [ ] Rate limit on AI endpoints
- [ ] Inputs validated with Pydantic (types, lengths, enums)
- [ ] Admin account exists and no public path creates another

---

## 10. Working rules

**Git**
- Feature branch, pull request into `dev`, one quick review (10 minutes). `dev` must always run.
- CI checks (`lint` and `test`) must pass on PRs into `dev`.
- Branch names: `b1/rls`, `b2/csv-import`, `b3/orders-status`, `b4/rx-extract`.
- Small PRs, merged often. Do not sit on a branch for a day.

**Contract changes**
- Adding a field: fine, announce it.
- Renaming, removing or retyping a field: needs the Frontend Lead's OK and a same-hour contract update.

**Migrations**
- Backend 1 only. Numbered files. If you need a column, ask in the team chat with the table, column, type and why.

**Bug reports**
- Format: endpoint, request sent, response received, response expected.
- The owner replies within 30 minutes.

**Blockers**
- Raise within 30 minutes. Do not sit stuck.

**Daily rhythm**
- 10-minute stand-up each morning: what I did, what I will do, what blocks me.
- 15-minute integration check each evening on the deployed URL.

**Announcing an endpoint turning real (copy this message)**
> `[endpoint]` is now real. Response shape unchanged. Tested with: `[sample request]`. Notes: `[anything the frontend must know]`.

---

## 11. Testing plan

| Area | Owner | What to test |
|---|---|---|
| Security | Backend 1 | Cross-user access fails for patients and pharmacies; role checks return 401 and 403 correctly |
| Nearby search | Backend 3 | Known coordinates return correct distances and ordering; unapproved pharmacies never appear; stale flag; empty result is not an error |
| Registration and admin | Backend 2 | Duplicate licence rejected; reject needs a reason; pharmacy cannot self-approve |
| Inventory | Backend 2 | Toggle changes status and `updated_at`; price validation |
| CSV import | Backend 2 | Empty file, wrong columns, duplicates, bad status, negative price, oversized file, unmatched medicine names |
| Orders | Backend 3 | Every allowed move works; every other move fails; prescription-only rule; stock check at order time; visibility rules |
| Smart search | Backend 4 | Typos, brand to generic, alternatives with same active ingredient |
| Prescription reader | Backend 4 | 3 sample images (clean, handwritten, messy); invalid JSON handling; timeout; `ai_unavailable` path; rate limit |
| Full path | All | Pharmacy registers, admin approves, pharmacy lists stock, patient searches, orders, pharmacy accepts, delivered. Run twice with fresh accounts. |

Use the deployed URL for the final runs, not localhost, and test on a real phone with slow data.

---

## 12. Risks specific to the backend

| Risk | Impact | Response |
|---|---|---|
| Supabase setup or PostGIS takes longer than planned | Blocks Day 1 | Stubs keep everyone moving; Backend 4 helps with seed data; escalate at 2 hours |
| `match_medicine` is late | Blocks CSV import and AI | Ship exact and alias match first, add fuzzy later behind the same signature |
| Merge conflicts | Wastes time | One owner per file; only Backend 4 edits `main.py`; announce shared-file edits first |
| Order rules are more complex than expected | Day 2 slip | Backend 2 takes read endpoints; keep the allowed-moves table in one place |
| Claude API errors or slow responses in the demo | Demo risk | Timeout, `ai_unavailable` fallback, backup recording, 3 pre-tested images |
| Free-tier cold starts on the host | Slow first request in the demo | Hit `/health` a few minutes before presenting; consider a keep-alive ping |
| Demo data gets messy | Embarrassing demo | Run `reseed.py` right before presenting; keep demo accounts documented |
| API key leaks | Cost and security | Env vars only; backend host only; rotate if exposed |

---

## 13. Demo-day backend checklist

- [ ] Deployed URL up; `/health` returns OK
- [ ] `/docs` page loads
- [ ] Reseed script run; demo accounts work (patient, pharmacy, admin)
- [ ] 3 to 5 real pharmacies approved and visible near the university
- [ ] Nearby search returns results around Nchiru
- [ ] Prescription flow tested with 3 sample images; fallback tested
- [ ] A fresh order goes from requested to delivered without errors
- [ ] All environment variables set on the host; no secrets in the repo
- [ ] Backup screen recording saved on two devices