"""Tests for 9-table SQLite schema, migrations, WAL mode, FKs, and refresh locks."""

import sqlite3
import pytest

from app.db.database import Database
from app.ingestion.sources_registry import DEFAULT_SOURCES, seed_default_sources

EXPECTED_TABLES = {
    "schema_migrations",
    "sources",
    "items",
    "item_sources",
    "digest_runs",
    "enrichment_runs",
    "interview_questions",
    "practice_sessions",
    "user_preferences",
    "reading_progress",
}


async def test_all_nine_tables_and_pragmas_exist(test_db: Database) -> None:
    async with test_db.connect() as conn:
        cur = await conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
        tables = {row["name"] for row in await cur.fetchall()}
        assert EXPECTED_TABLES.issubset(tables)

        fk_cur = await conn.execute("PRAGMA foreign_keys")
        assert (await fk_cur.fetchone())[0] == 1

        wal_cur = await conn.execute("PRAGMA journal_mode")
        assert (await wal_cur.fetchone())[0].lower() == "wal"

        # Idempotent re-initialization does not fail or re-apply migration
        applied_second = await test_db.initialize()
        assert applied_second == []


async def test_foreign_key_constraint_enforced(test_db: Database) -> None:
    async with test_db.connect() as conn:
        with pytest.raises(Exception):
            await conn.execute(
                """
                INSERT INTO item_sources (item_id, source_slug, source_name, url, discovered_at)
                VALUES (999999, 'x', 'X', 'https://example.com', '2026-12-03T00:00:00Z')
                """
            )


async def test_source_seeding_preserves_user_toggles(test_db: Database) -> None:
    async with test_db.connect() as conn:
        cur = await conn.execute("SELECT COUNT(*) AS c FROM sources")
        assert (await cur.fetchone())["c"] == len(DEFAULT_SOURCES)

        await conn.execute("UPDATE sources SET enabled = 0 WHERE slug = 'openai-blog'")
        await conn.commit()
        await seed_default_sources(conn)

        cur2 = await conn.execute("SELECT enabled FROM sources WHERE slug = 'openai-blog'")
        assert (await cur2.fetchone())["enabled"] == 0


async def test_refresh_lock_prevents_concurrent_runs_and_recovers_on_init(test_db: Database) -> None:
    acquired1, run_id1 = await test_db.acquire_refresh_lock("2026-12-03", trigger_type="manual")
    assert acquired1 is True

    acquired2, active_id = await test_db.acquire_refresh_lock("2026-12-03", trigger_type="manual")
    assert acquired2 is False
    assert active_id == run_id1

    # Simulate restart recovery
    await test_db.initialize()
    async with test_db.connect() as conn:
        cur = await conn.execute("SELECT status FROM digest_runs WHERE id = ?", (run_id1,))
        assert (await cur.fetchone())["status"] == "failed"

    acquired3, run_id3 = await test_db.acquire_refresh_lock("2026-12-03", trigger_type="manual")
    assert acquired3 is True
    assert run_id3 != run_id1
