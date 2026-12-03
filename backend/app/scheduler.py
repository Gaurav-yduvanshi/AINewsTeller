"""APScheduler daily refresh integration."""

import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import Settings
from app.db.database import Database
from app.ingestion.service import run_ingestion

logger = logging.getLogger(__name__)


def create_scheduler(db: Database, settings: Settings) -> AsyncIOScheduler | None:
    """Create and configure daily APScheduler job if AUTO_REFRESH_CRON_HOUR is set."""
    if settings.auto_refresh_cron_hour is None:
        return None

    scheduler = AsyncIOScheduler(timezone=settings.tz)

    async def _scheduled_refresh() -> None:
        logger.info("Starting scheduled daily refresh (tz=%s)", settings.timezone)
        await run_ingestion(
            db,
            settings,
            trigger_type="scheduled",
            lock_owner="scheduler",
        )

    scheduler.add_job(
        _scheduled_refresh,
        trigger=CronTrigger(hour=settings.auto_refresh_cron_hour, minute=0, timezone=settings.tz),
        id="daily_ainews_refresh",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    return scheduler
