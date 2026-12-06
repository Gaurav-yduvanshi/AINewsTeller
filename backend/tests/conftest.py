"""Shared pytest fixtures for ainews Phase 1 tests."""

from pathlib import Path
import pytest

from app.config import Settings, get_settings
from app.db.database import Database
from app.ingestion.sources_registry import seed_default_sources


@pytest.fixture
def test_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    db_path = tmp_path / "test_ainews.db"
    editions_dir = tmp_path / "editions"
    monkeypatch.setenv("AINEWS_DB_PATH", str(db_path))
    monkeypatch.setenv("EDITIONS_DIR", str(editions_dir))
    monkeypatch.setenv("TIMEZONE", "Asia/Kolkata")
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    monkeypatch.setenv("AUTO_REFRESH_CRON_HOUR", "")
    get_settings.cache_clear()
    settings = get_settings()
    yield settings
    get_settings.cache_clear()


@pytest.fixture
async def test_db(test_settings: Settings) -> Database:
    db = Database(test_settings.ainews_db_path)
    await db.initialize()
    async with db.connect() as conn:
        await seed_default_sources(conn)
    return db
