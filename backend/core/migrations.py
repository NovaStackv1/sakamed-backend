"""Simple idempotent SQL migration runner for PostgreSQL."""

import logging
import os
from pathlib import Path

import psycopg

from core.config import settings

logger = logging.getLogger("sakamed.migrations")

# Fixed advisory lock key so concurrent workers/containers never race on startup.
MIGRATION_LOCK_ID = 482719304


def find_migrations_dir() -> Path:
    if env_dir := os.getenv("MIGRATIONS_DIR"):
        return Path(env_dir)

    backend_root = Path(__file__).resolve().parent.parent
    candidates = [
        backend_root.parent / "db" / "migrations",
        Path("/app/db/migrations"),
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("Could not locate db/migrations directory")


def run_migrations(
    database_url: str | None = None, migrations_dir: Path | None = None
) -> list[str]:
    """Apply pending *.sql migrations in filename order. Returns applied filenames."""
    dsn = database_url or settings.database_url
    if not dsn:
        raise RuntimeError("DATABASE_URL is not set")

    folder = migrations_dir or find_migrations_dir()
    files = sorted(folder.glob("*.sql"))
    applied_now: list[str] = []

    with psycopg.connect(dsn) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_LOCK_ID,))
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS public.schema_migrations (
                    filename text PRIMARY KEY,
                    applied_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )
            conn.commit()

            already_applied = {
                row[0]
                for row in conn.execute("SELECT filename FROM public.schema_migrations").fetchall()
            }

            for sql_file in files:
                if sql_file.name in already_applied:
                    continue
                sql_text = sql_file.read_text(encoding="utf-8")
                with conn.transaction():
                    conn.execute(sql_text)
                    conn.execute(
                        "INSERT INTO public.schema_migrations (filename) VALUES (%s)",
                        (sql_file.name,),
                    )
                logger.info("Applied migration %s", sql_file.name)
                applied_now.append(sql_file.name)
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (MIGRATION_LOCK_ID,))
            conn.commit()

    return applied_now


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    applied = run_migrations()
    if applied:
        print("Applied migrations:", ", ".join(applied))
    else:
        print("Database schema is already up to date.")
