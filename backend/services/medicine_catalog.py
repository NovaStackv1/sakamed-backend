"""Reads the medicines list (and in-stock alternatives) from Postgres.

Local development falls back to data/medicines_sample.json when the database
is not ready yet, so you are never blocked by Backend 1's seed data.
"""

import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from core.config import settings
from core.errors import AppError

logger = logging.getLogger("sakamed.catalog")

SAMPLE_FILE = Path(__file__).resolve().parent.parent / "data" / "medicines_sample.json"
CACHE_SECONDS = 300  # medicines change rarely, so do not hit the database on every search

_cache: dict = {"items": [], "loaded_at": 0.0}


@dataclass(frozen=True)
class Medicine:
    id: str
    generic_name: str
    brand_names: tuple[str, ...]
    strength: str | None
    form: str | None
    requires_prescription: bool

    @property
    def display_name(self) -> str:
        return f"{self.generic_name.title()} {self.strength or ''}".strip()


def _from_row(row: dict) -> Medicine:
    return Medicine(
        id=str(row["id"]),
        generic_name=row["generic_name"],
        brand_names=tuple(b for b in (row.get("brand_names") or []) if b),
        strength=row.get("strength"),
        form=row.get("form"),
        requires_prescription=bool(row.get("requires_prescription")),
    )


def _connect():
    return psycopg.connect(settings.database_url, row_factory=dict_row, connect_timeout=5)


def _load_from_database() -> list[Medicine]:
    sql = """
        SELECT id, generic_name, brand_names, strength, form, requires_prescription
        FROM medicines
    """
    with _connect() as conn:
        return [_from_row(r) for r in conn.execute(sql).fetchall()]


def _load_sample_file() -> list[Medicine]:
    return [_from_row(r) for r in json.loads(SAMPLE_FILE.read_text())]


def get_catalog() -> list[Medicine]:
    """All medicines, cached for a few minutes."""
    now = time.monotonic()
    if _cache["items"] and now - _cache["loaded_at"] < CACHE_SECONDS:
        return _cache["items"]

    try:
        items = _load_from_database()
    except Exception:
        logger.exception("Could not load medicines from the database")
        if settings.env != "local":
            raise AppError("internal_error", "The medicine list is unavailable.", 500) from None
        logger.warning("Using the sample medicine list (local only)")
        items = _load_sample_file()

    _cache.update(items=items, loaded_at=now)
    return items


def find_in_stock_alternatives(medicine: Medicine, limit: int = 5) -> list[Medicine]:
    """Other medicines with the same active ingredient that an approved pharmacy has in stock.

    These are suggestions only: the pharmacist confirms any substitution.
    Alternatives are a bonus, so a database problem returns an empty list instead of
    failing the search.
    """
    sql = """
        SELECT DISTINCT m.id, m.generic_name, m.brand_names, m.strength, m.form,
               m.requires_prescription
        FROM medicines m
        JOIN inventory i ON i.medicine_id = m.id
        JOIN pharmacies p ON p.id = i.pharmacy_id
        WHERE p.status = 'approved'
          AND i.status = 'in_stock'
          AND lower(m.generic_name) = lower(%s)
          AND m.id <> %s
        LIMIT %s
    """
    try:
        with _connect() as conn:
            rows = conn.execute(sql, (medicine.generic_name, medicine.id, limit)).fetchall()
        return [_from_row(r) for r in rows]
    except Exception:
        logger.exception("Could not load alternatives")
        return []
