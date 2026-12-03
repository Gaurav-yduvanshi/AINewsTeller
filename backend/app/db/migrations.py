"""Versioned SQLite schema migrations for ainews."""

from collections.abc import Awaitable, Callable
import aiosqlite

MigrationFn = Callable[[aiosqlite.Connection], Awaitable[None]]


async def _migration_001_initial_schema(conn: aiosqlite.Connection) -> None:
    """Create the initial 9-table schema, foreign keys, and indexes."""
    await conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            source_type TEXT NOT NULL,          -- 'rss' | 'hn' | 'arxiv' | 'hf_papers' | 'github'
            url TEXT NOT NULL,
            category TEXT NOT NULL,             -- 'lab_blog' | 'news' | 'research' | 'community' | 'code'
            enabled INTEGER NOT NULL DEFAULT 1,
            last_fetched_at TEXT,
            last_success_at TEXT,
            consecutive_failures INTEGER NOT NULL DEFAULT 0,
            last_error TEXT
        );

        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            external_id TEXT UNIQUE NOT NULL,
            canonical_url TEXT UNIQUE NOT NULL,
            content_hash TEXT NOT NULL,
            duplicate_group_id TEXT NOT NULL,
            item_type TEXT NOT NULL,            -- 'news' | 'paper' | 'repo'
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            source_slug TEXT NOT NULL,
            source_name TEXT NOT NULL,
            authors TEXT NOT NULL DEFAULT '',
            published_at TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            digest_date TEXT NOT NULL,          -- YYYY-MM-DD in configured timezone
            raw_snippet TEXT NOT NULL DEFAULT '',
            raw_content TEXT NOT NULL DEFAULT '',
            extraction_status TEXT NOT NULL DEFAULT 'pending',   -- 'pending' | 'full_text' | 'snippet_only' | 'failed'
            enrichment_status TEXT NOT NULL DEFAULT 'pending',   -- 'pending' | 'enriched' | 'cached' | 'fallback' | 'failed'
            content_quality_score REAL NOT NULL DEFAULT 0.0,
            summary_short TEXT NOT NULL DEFAULT '',
            summary_detailed_json TEXT NOT NULL DEFAULT '{}',
            topics_json TEXT NOT NULL DEFAULT '[]',
            metadata_json TEXT NOT NULL DEFAULT '{}',
            importance_score REAL NOT NULL DEFAULT 5.0,
            interview_score REAL NOT NULL DEFAULT 0.0,
            score_source TEXT NOT NULL DEFAULT 'heuristic',      -- 'llm' | 'heuristic'
            rubric_json TEXT NOT NULL DEFAULT '{}',
            interview_tracks_json TEXT NOT NULL DEFAULT '[]',
            enrichment_mode TEXT NOT NULL DEFAULT 'pending',     -- 'nvidia:...' | 'deterministic' | 'pending'
            last_enriched_at TEXT,
            is_bookmarked INTEGER NOT NULL DEFAULT 0,
            is_read INTEGER NOT NULL DEFAULT 0
        );

        CREATE INDEX IF NOT EXISTS idx_items_digest_date ON items(digest_date);
        CREATE INDEX IF NOT EXISTS idx_items_type_date ON items(item_type, digest_date);
        CREATE INDEX IF NOT EXISTS idx_items_content_hash ON items(content_hash);
        CREATE INDEX IF NOT EXISTS idx_items_dup_group ON items(duplicate_group_id);
        CREATE INDEX IF NOT EXISTS idx_items_interview ON items(interview_score DESC, digest_date);

        CREATE TABLE IF NOT EXISTS item_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            source_slug TEXT NOT NULL,
            source_name TEXT NOT NULL,
            url TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            relationship TEXT NOT NULL DEFAULT 'primary', -- 'primary' | 'related_coverage' | 'discussion' | 'code_repo'
            discovered_at TEXT NOT NULL,
            UNIQUE(item_id, url)
        );

        CREATE INDEX IF NOT EXISTS idx_item_sources_item_id ON item_sources(item_id);

        CREATE TABLE IF NOT EXISTS digest_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            digest_date TEXT NOT NULL,
            trigger_type TEXT NOT NULL DEFAULT 'manual', -- 'manual' | 'scheduled' | 'cli'
            started_at TEXT NOT NULL,
            finished_at TEXT,
            status TEXT NOT NULL,                        -- 'running' | 'completed' | 'partial' | 'failed'
            lock_owner TEXT,
            items_fetched INTEGER NOT NULL DEFAULT 0,
            items_clustered INTEGER NOT NULL DEFAULT 0,
            items_enriched INTEGER NOT NULL DEFAULT 0,
            error_log_json TEXT NOT NULL DEFAULT '[]'
        );

        CREATE INDEX IF NOT EXISTS idx_digest_runs_status ON digest_runs(status, started_at DESC);

        CREATE TABLE IF NOT EXISTS enrichment_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            digest_run_id INTEGER NOT NULL REFERENCES digest_runs(id) ON DELETE CASCADE,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            requests_total INTEGER NOT NULL DEFAULT 0,
            requests_succeeded INTEGER NOT NULL DEFAULT 0,
            requests_failed INTEGER NOT NULL DEFAULT 0,
            rate_limit_errors INTEGER NOT NULL DEFAULT 0,
            invalid_json_errors INTEGER NOT NULL DEFAULT 0,
            fallback_count INTEGER NOT NULL DEFAULT 0,
            cache_hits INTEGER NOT NULL DEFAULT 0,
            avg_latency_ms REAL NOT NULL DEFAULT 0.0
        );

        CREATE INDEX IF NOT EXISTS idx_enrichment_runs_digest ON enrichment_runs(digest_run_id);

        CREATE TABLE IF NOT EXISTS interview_questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            track TEXT NOT NULL,                 -- 'applied_ml' | 'system_design' | 'research' | 'industry'
            level TEXT NOT NULL,                 -- 'understand' | 'explain' | 'apply'
            difficulty TEXT NOT NULL,            -- 'Core' | 'Deep Dive' | 'Staff/Design'
            question_type TEXT NOT NULL,         -- 'fundamental' | 'technical' | 'implementation' | 'system_design' | 'critical_thinking'
            question TEXT NOT NULL,
            answer_framework_json TEXT NOT NULL DEFAULT '[]',
            follow_up TEXT NOT NULL DEFAULT '',
            topics_json TEXT NOT NULL DEFAULT '[]',
            score_source TEXT NOT NULL DEFAULT 'heuristic',
            next_review_at TEXT,
            ease_factor REAL NOT NULL DEFAULT 2.5,
            interval_days INTEGER NOT NULL DEFAULT 0,
            repetitions INTEGER NOT NULL DEFAULT 0,
            last_practiced_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_iq_item_id ON interview_questions(item_id);
        CREATE INDEX IF NOT EXISTS idx_iq_track_level ON interview_questions(track, level, difficulty);
        CREATE INDEX IF NOT EXISTS idx_iq_next_review ON interview_questions(next_review_at);

        CREATE TABLE IF NOT EXISTS practice_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question_id INTEGER NOT NULL REFERENCES interview_questions(id) ON DELETE CASCADE,
            practiced_at TEXT NOT NULL,
            confidence_rating INTEGER NOT NULL CHECK (confidence_rating BETWEEN 1 AND 5),
            notes TEXT NOT NULL DEFAULT ''
        );

        CREATE INDEX IF NOT EXISTS idx_ps_question ON practice_sessions(question_id, practiced_at DESC);

        CREATE TABLE IF NOT EXISTS user_preferences (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reading_progress (
            edition_key TEXT PRIMARY KEY,
            item_id INTEGER REFERENCES items(id) ON DELETE SET NULL,
            chapter_index INTEGER NOT NULL DEFAULT 0,
            scroll_pct REAL NOT NULL DEFAULT 0.0,
            updated_at TEXT NOT NULL
        );
        """
    )


MIGRATIONS: list[tuple[int, str, MigrationFn]] = [
    (1, "001_initial_schema", _migration_001_initial_schema),
]


async def apply_migrations(conn: aiosqlite.Connection) -> list[str]:
    """Run all unapplied migrations inside transactions and return applied names."""
    await conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
        """
    )
    await conn.commit()

    cursor = await conn.execute("SELECT version FROM schema_migrations")
    applied_versions = {row[0] for row in await cursor.fetchall()}

    applied_now: list[str] = []
    for version, name, migration_fn in MIGRATIONS:
        if version in applied_versions:
            continue
        await migration_fn(conn)
        await conn.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, datetime('now'))",
            (version, name),
        )
        await conn.commit()
        applied_now.append(name)

    return applied_now
