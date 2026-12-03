"""Headless CLI for ainews refresh and static GitHub Pages export."""

import argparse
import asyncio
from datetime import datetime, timedelta
import json
from pathlib import Path

from app.config import Settings, get_settings
from app.db.database import Database
from app.enrichment.interview_engine import get_daily_challenge, list_interview_questions
from app.export.epub_builder import (
    build_epub_bytes,
    edition_archive_path,
    load_edition_data,
)
from app.export.opds import build_opds_date_xml, build_opds_root_xml
from app.ingestion.service import (
    current_digest_date,
    get_enrichment_health,
    get_run_by_id,
    list_archive_dates,
    run_ingestion,
)
from app.ingestion.sources_registry import seed_default_sources
from app.schemas import DigestCounts, DigestResponse, HealthResponse


async def cli_refresh(
    *,
    force_reenrich: bool = False,
    digest_date: str | None = None,
    settings: Settings | None = None,
) -> int:
    """Run ingestion, enrichment, and EPUB archiving headlessly."""
    cfg = settings or get_settings()
    db = Database(cfg.ainews_db_path)
    await db.initialize()
    async with db.connect() as conn:
        await seed_default_sources(conn)

    started, run_id = await run_ingestion(
        db,
        cfg,
        trigger_type="cli",
        lock_owner="cli",
        digest_date=digest_date,
        force_reenrich=force_reenrich,
    )
    run = await get_run_by_id(db, run_id)
    print(
        f"Refresh run #{run_id} (started={started}): "
        f"status={run.status if run else 'unknown'}, "
        f"fetched={run.items_fetched if run else 0}, "
        f"clustered={run.items_clustered if run else 0}, "
        f"enriched={run.items_enriched if run else 0}"
    )
    if run and run.status == "failed":
        return 1
    return 0


async def export_static_site(
    *,
    out_dir: Path,
    base_url: str = "/",
    retention_days: int = 90,
    settings: Settings | None = None,
) -> dict[str, int]:
    """Export static JSON APIs, EPUB editions, and OPDS XML feeds into out_dir."""
    cfg = settings or get_settings()
    db = Database(cfg.ainews_db_path)
    await db.initialize()
    async with db.connect() as conn:
        await seed_default_sources(conn)

    api_dir = out_dir / "api"
    digest_dir = api_dir / "digest"
    interview_dir = api_dir / "interview"
    archive_dir = api_dir / "archive"
    opds_dir = api_dir / "opds"
    editions_out_dir = out_dir / "editions"

    for d in (api_dir, digest_dir, interview_dir, archive_dir, opds_dir, editions_out_dir):
        d.mkdir(parents=True, exist_ok=True)

    provider, model = cfg.resolve_active_provider()
    latest_run = await get_run_by_id(db)
    enrichment_health = await get_enrichment_health(db)
    health_payload = HealthResponse(
        status="ok",
        db_path="static-export",
        timezone=cfg.timezone,
        active_provider=provider,
        active_model=model,
        latest_run=latest_run,
        enrichment_health=enrichment_health,
    )
    (api_dir / "health.json").write_text(health_payload.model_dump_json(indent=2), encoding="utf-8")

    dates = await list_archive_dates(db)
    (archive_dir / "dates.json").write_text(
        json.dumps([d.model_dump() for d in dates], indent=2),
        encoding="utf-8",
    )

    cutoff_date = (datetime.now(cfg.tz) - timedelta(days=retention_days)).strftime("%Y-%m-%d")
    epubs_written = 0
    digests_written = 0

    for idx, d_info in enumerate(dates):
        d_str = d_info.digest_date
        target_date, items, questions_map = await load_edition_data(db, cfg, digest_date=d_str)
        counts = DigestCounts(
            total=len(items),
            news=sum(1 for i in items if i.item_type == "news"),
            papers=sum(1 for i in items if i.item_type == "paper"),
            repos=sum(1 for i in items if i.item_type == "repo"),
            interview=sum(1 for i in items if i.interview_score >= 6.0),
            bookmarked=0,
        )
        digest_obj = DigestResponse(digest_date=target_date, counts=counts, items=items)
        digest_json = digest_obj.model_dump_json(indent=2)
        (digest_dir / f"{target_date}.json").write_text(digest_json, encoding="utf-8")
        if idx == 0:
            (digest_dir / "latest.json").write_text(digest_json, encoding="utf-8")
        digests_written += 1

        if target_date >= cutoff_date:
            for edition in ("full", "news", "papers", "interview"):
                epub_bytes = build_epub_bytes(
                    digest_date=target_date,
                    edition=edition,  # type: ignore[arg-type]
                    items=items,
                    questions_by_item=questions_map,
                )
                epub_path = edition_archive_path(editions_out_dir, target_date, edition)
                epub_path.parent.mkdir(parents=True, exist_ok=True)
                epub_path.write_bytes(epub_bytes)
                epubs_written += 1

            date_opds = build_opds_date_xml(target_date, static_base_url=base_url)
            (opds_dir / f"{target_date}.xml").write_text(date_opds, encoding="utf-8")

    if not dates:
        empty = DigestResponse(
            digest_date=current_digest_date(cfg),
            counts=DigestCounts(),
            items=[],
        )
        (digest_dir / "latest.json").write_text(empty.model_dump_json(indent=2), encoding="utf-8")

    challenge = await get_daily_challenge(db, cfg, size=5)
    (interview_dir / "challenge.json").write_text(
        challenge.model_dump_json(indent=2), encoding="utf-8"
    )

    all_questions = await list_interview_questions(db, limit=500)
    (interview_dir / "questions.json").write_text(
        json.dumps([q.model_dump() for q in all_questions], indent=2),
        encoding="utf-8",
    )

    retained_dates = [d for d in dates if d.digest_date >= cutoff_date]
    root_opds = build_opds_root_xml(retained_dates, static_base_url=base_url)
    (api_dir / "opds.xml").write_text(root_opds, encoding="utf-8")

    return {"digests": digests_written, "epubs": epubs_written, "questions": len(all_questions)}


def main() -> None:
    parser = argparse.ArgumentParser(prog="ainews-cli", description="ainews headless CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_refresh = sub.add_parser("refresh", help="Run ingestion, enrichment, and EPUB archiving")
    p_refresh.add_argument("--force-reenrich", action="store_true")
    p_refresh.add_argument("--date", default=None, help="Override YYYY-MM-DD digest date")

    p_export = sub.add_parser("export-static", help="Export static JSON, EPUB, and OPDS bundle")
    p_export.add_argument("--out", required=True, help="Output directory (e.g. ../frontend/dist)")
    p_export.add_argument("--base-url", default="/", help="Public base URL for OPDS absolute links")
    p_export.add_argument("--retention-days", type=int, default=90)

    args = parser.parse_args()
    if args.command == "refresh":
        raise SystemExit(
            asyncio.run(cli_refresh(force_reenrich=args.force_reenrich, digest_date=args.date))
        )
    if args.command == "export-static":
        summary = asyncio.run(
            export_static_site(
                out_dir=Path(args.out),
                base_url=args.base_url,
                retention_days=args.retention_days,
            )
        )
        print(f"Static export complete: {summary}")


if __name__ == "__main__":
    main()
