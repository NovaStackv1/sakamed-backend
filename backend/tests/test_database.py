import os

import httpx
import psycopg
import pytest

from core.config import settings
from core.db import execute, get_pool, query_all, query_one

TABLES = ["profiles", "pharmacies", "medicines", "inventory", "orders", "order_items"]


def test_all_tables_exist_with_rls_on(live):
    rows = query_all(
        "select relname, relrowsecurity from pg_class "
        "where relnamespace = 'public'::regnamespace and relname::text = any(%s)",
        (TABLES,),
    )
    assert {row["relname"] for row in rows} == set(TABLES)
    assert all(row["relrowsecurity"] for row in rows), "RLS is off on at least one table"


@pytest.mark.parametrize("table", TABLES)
def test_browser_key_cannot_read_tables(live, table):
    """The anon key ships in the frontend. It must see nothing."""
    response = httpx.get(
        f"{settings.supabase_url}/rest/v1/{table}",
        params={"select": "*"},
        headers={"apikey": os.environ["SUPABASE_ANON_KEY"]},
        timeout=20,
    )
    assert response.status_code in (200, 401, 403, 404)
    if response.status_code == 200:
        assert response.json() == []


def test_seed_data_is_present(live):
    assert query_one("select count(*) as n from medicines")["n"] >= 40
    by_status = {
        r["status"]: r["n"]
        for r in query_all("select status, count(*) as n from pharmacies group by status")
    }
    assert by_status.get("approved", 0) >= 10
    assert by_status.get("pending", 0) >= 1
    assert by_status.get("rejected", 0) >= 1


def test_postgis_nearby_is_sorted_and_within_radius(live):
    lat = float(os.getenv("SEED_CENTER_LAT", "0.05"))
    lng = float(os.getenv("SEED_CENTER_LNG", "37.65"))
    rows = query_all(
        "select st_distance(location, st_setsrid(st_makepoint(%s, %s), 4326)::geography) "
        "/ 1000 as km "
        "from pharmacies where status = 'approved' "
        "and st_dwithin(location, st_setsrid(st_makepoint(%s, %s), 4326)::geography, 5000) "
        "order by km",
        (lng, lat, lng, lat),  # longitude first
    )
    kms = [float(row["km"]) for row in rows]
    assert len(kms) >= 5
    assert kms == sorted(kms)
    assert max(kms) <= 5


def test_invalid_role_is_rejected_by_the_database(live):
    patient = query_one("select id from profiles where role = 'patient' limit 1")
    with pytest.raises(psycopg.errors.CheckViolation):
        execute("update profiles set role = 'superuser' where id = %s", (patient["id"],))


def test_updated_at_is_stamped_by_the_database(live):
    with get_pool().connection() as conn:
        before = conn.execute("select id, updated_at from inventory limit 1").fetchone()
        conn.execute("update inventory set price = price where id = %s", (before["id"],))
        after = conn.execute(
            "select updated_at from inventory where id = %s", (before["id"],)
        ).fetchone()
        conn.rollback()  # leave the demo data exactly as it was
    assert after["updated_at"] > before["updated_at"]
