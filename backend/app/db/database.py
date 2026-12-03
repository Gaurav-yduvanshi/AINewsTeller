"""Async SQLite connection manager and lock/lifecycle helpers."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import AsyncIterator

import aiosqlite

from app.config import get_settings
from app.db.migrations import apply_migrations


def utc_now_iso() -> str:
    """Return ISO-8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


class Database:
    """Async SQLite wrapper enforcing WAL mode, foreign keys, and migrations."""

    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)

    async def initialize(self) -> list[str]:
        """Ensure parent directory exists, run migrations, and mark stale runs failed."""
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with self.connect() as conn:
            applied = await apply_migrations(conn)
            # Recover any runs left in 'running' state after an unexpected crash/restart
            await conn.execute(
                """
                UPDATE digest_runs
                SET status = 'failed',
                    finished_at = ?,
                    error_log_json = ?
                WHERE status = 'running'
                """,
                (
                    utc_now_iso(),
                    json.dumps(["Interrupted by server restart before completion."]),
                ),
            )
            await conn.commit()
            return applied

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[aiosqlite.Connection]:
        """Open an async connection configured with WAL mode and foreign keys."""
        conn = await aiosqlite.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = aiosqlite.Row
        try:
            await conn.execute("PRAGMA journal_mode=WAL;")
            await conn.execute("PRAGMA foreign_keys=ON;")
            await conn.execute("PRAGMA busy_timeout=5000;")
            yield conn
        finally:
            await conn.close()

    async def acquire_refresh_lock(
        self,
        digest_date: str,
        trigger_type: str = "manual",
        lock_owner: str = "api",
    ) -> tuple[bool, int]:
        """Atomically check for an active run and insert a new 'running' row.

        Returns (acquired, run_id). If another run is active, returns (False, active_run_id).
        """
        async with self.connect() as conn:
            await conn.execute("BEGIN IMMEDIATE")
            try:
                cursor = await conn.execute(
                    "SELECT id FROM digest_runs WHERE status = 'running' ORDER BY id DESC LIMIT 1"
                )
                row = await cursor.fetchone()
                if row is not None:
                    await conn.rollback()
                    return (False, int(row["id"]))

                cursor = await conn.execute(
                    """
                    INSERT INTO digest_runs (digest_date, trigger_type, started_at, status, lock_owner)
                    VALUES (?, ?, ?, 'running', ?)
                    """,
                    (digest_date, trigger_type, utc_now_iso(), lock_owner),
                )
                run_id = int(cursor.lastrowid)
                await conn.commit()
                return (True, run_id)
            except Exception:
                await conn.rollback()
                raise

    async def finish_refresh_run(
        self,
        run_id: int,
        status: str,
        items_fetched: int,
        items_clustered: int,
        items_enriched: int,
        errors: list[str],
    ) -> None:
        """Finalize a digest run and release the lock."""
        async with self.connect() as conn:
            await conn.execute(
                """
                UPDATE digest_runs
                SET finished_at = ?,
                    status = ?,
                    items_fetched = ?,
                    items_clustered = ?,
                    items_enriched = ?,
                    error_log_json = ?
                WHERE id = ?
                """,
                (
                    utc_now_iso(),
                    status,
                    items_fetched,
                    items_clustered,
                    items_enriched,
                    json.dumps(errors),
                    run_id,
                ),
            )
            await conn.commit()


_db_instance: Database | None = None


def get_db() -> Database:
    """Return singleton Database instance configured from settings."""
    global _db_instance
    settings = get_settings()
    if _db_instance is None or _db_instance.db_path != settings.ainews_db_path:
        _db_instance = Database(settings.ainews_db_path)
    return _db_instance
