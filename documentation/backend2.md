# Backend 2: Pharmacy and Inventory

Backend 2 owns pharmacy registration and profile management, admin review, stock management, and CSV stock import.

## Implemented

- Pharmacy registration, own-profile read/update, and admin list/approve/reject routes.
- Inventory list and stock update routes. Pharmacy identity is derived from the authenticated user; users can only read or update their own pharmacy's stock.
- CSV parsing and upload with row-level failures, last-valid-row-wins duplicate handling, a 1 MiB file limit, and a 1,000 data-row limit (header excluded).

## Tests

Run commands from `backend/` with the project dependencies installed and `backend/.env` configured:

```bash
# Backend 2 live tests and CSV importer unit tests
RUN_LIVE_TESTS=1 pytest -q tests/test_pharmacies.py tests/test_inventory.py tests/test_csv_importer.py

# CSV importer unit tests only; does not create Supabase users
pytest -q tests/test_csv_importer.py
```

`RUN_LIVE_TESTS=1` is required for the tests that create temporary Supabase users. Use a test/staging project, not production. The fixture removes those users after each test; related pharmacy and inventory rows are removed by database cascades.

### Coverage

- `test_pharmacies.py`: creates two pharmacy users, registers a pharmacy for each, and checks `/pharmacies/me` returns the authenticated user's pharmacy.
- `test_inventory.py`: creates two pharmacies, approves them for setup, adds the same medicine to each, and checks that inventory reads and updates stay scoped to the owner.
- `test_csv_importer.py`: verifies exactly 1,000 data rows are accepted and 1,001 are rejected. It does not test the HTTP CSV upload route or the 1 MiB upload-size boundary.

The current tests do not cover every pharmacy/admin validation case, CSV row-error case, or the end-to-end CSV upload response yet.
More testing capable on frontend intergation. :) 
