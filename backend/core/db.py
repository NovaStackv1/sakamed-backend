import threading

from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from core.config import settings

Query = str | sql.Composable

_pool: ConnectionPool | None = None
_lock = threading.Lock()


def get_pool() -> ConnectionPool:
    """Created on first use, so we do not need to touch main.py."""
    global _pool
    if _pool is None:
        with _lock:
            if _pool is None:
                if not settings.database_url:
                    raise RuntimeError("DATABASE_URL is not set. Fill in backend/.env")
                _pool = ConnectionPool(
                    conninfo=settings.database_url,
                    min_size=1,
                    max_size=5,
                    timeout=10,
                    # dict rows: row["role"] instead of row[1].
                    # prepare_threshold=None: required for Supabase's pooler.
                    kwargs={"row_factory": dict_row, "prepare_threshold": None},
                    open=True,
                )
    return _pool


def query_one(query: Query, params=None) -> dict | None:
    with get_pool().connection() as conn:
        return conn.execute(query, params).fetchone()


def query_all(query: Query, params=None) -> list[dict]:
    with get_pool().connection() as conn:
        return conn.execute(query, params).fetchall()


def execute(query: Query, params=None) -> int:
    """Run a write. Returns the number of rows changed."""
    with get_pool().connection() as conn:
        return conn.execute(query, params).rowcount
