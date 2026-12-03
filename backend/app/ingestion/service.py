"""Consolidated ingestion service orchestrating fetch, extraction, clustering, and SQLite persistence."""

import asyncio
from datetime import datetime
import json
import logging
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.db.database import Database, utc_now_iso
from app.enrichment.pipeline import enrich_pending_items
from app.ingestion.dedup import ClusteredItem, cluster_and_deduplicate, pre_dedup_exact_urls
from app.ingestion.fetchers import USER_AGENT, extract_full_text_for_items, fetch_source_items
from app.schemas import (
    ArchiveDateOut,
    DigestCounts,
    DigestResponse,
    DigestRunOut,
    EnrichmentRunOut,
    InterviewQuestionOut,
    ItemOut,
    ItemSourceOut,
    ProviderHealthOut,
    RawFetchedItem,
)

logger = logging.getLogger(__name__)


def current_digest_date(settings: Settings) -> str:
    """Return today's YYYY-MM-DD in the configured timezone (default Asia/Kolkata)."""
    return datetime.now(settings.tz).strftime("%Y-%m-%d")


async def _persist_clustered_items(
    db: Database,
    clustered_items: list[ClusteredItem],
    digest_date: str,
) -> int:
    """Insert or update clustered items and item_sources in SQLite.

    Reuses existing enrichment when content_hash is unchanged.
    """
    now = utc_now_iso()
    persisted_count = 0

    async with db.connect() as conn:
        for c_item in clustered_items:
            p = c_item.primary
            cursor = await conn.execute(
                "SELECT id, content_hash, enrichment_status FROM items WHERE external_id = ?",
                (c_item.external_id,),
            )
            existing = await cursor.fetchone()

            if existing is None:
                cur = await conn.execute(
                    """
                    INSERT INTO items (
                        external_id, canonical_url, content_hash, duplicate_group_id,
                        item_type, title, url, source_slug, source_name, authors,
                        published_at, fetched_at, digest_date, raw_snippet, raw_content,
                        extraction_status, enrichment_status, content_quality_score,
                        metadata_json, summary_short
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)
                    """,
                    (
                        c_item.external_id,
                        c_item.canonical_url,
                        c_item.content_hash,
                        c_item.duplicate_group_id,
                        p.item_type,
                        p.title,
                        p.url,
                        p.source_slug,
                        p.source_name,
                        p.authors,
                        p.published_at,
                        now,
                        digest_date,
                        p.raw_snippet,
                        p.raw_content,
                        c_item.extraction_status,
                        c_item.content_quality_score,
                        json.dumps(c_item.merged_metadata),
                        (p.raw_snippet or p.raw_content)[:360],
                    ),
                )
                item_id = int(cur.lastrowid)
            else:
                item_id = int(existing["id"])
                hash_changed = existing["content_hash"] != c_item.content_hash
                next_enrichment_status = (
                    "pending"
                    if hash_changed
                    else (
                        "cached"
                        if existing["enrichment_status"] == "enriched"
                        else existing["enrichment_status"]
                    )
                )
                await conn.execute(
                    """
                    UPDATE items
                    SET canonical_url = ?,
                        content_hash = ?,
                        duplicate_group_id = ?,
                        title = ?,
                        url = ?,
                        source_slug = ?,
                        source_name = ?,
                        authors = CASE WHEN ? != '' THEN ? ELSE authors END,
                        fetched_at = ?,
                        digest_date = ?,
                        raw_snippet = CASE WHEN length(?) > length(raw_snippet) THEN ? ELSE raw_snippet END,
                        raw_content = CASE WHEN length(?) > length(raw_content) THEN ? ELSE raw_content END,
                        extraction_status = ?,
                        enrichment_status = ?,
                        content_quality_score = MAX(content_quality_score, ?),
                        metadata_json = ?
                    WHERE id = ?
                    """,
                    (
                        c_item.canonical_url,
                        c_item.content_hash,
                        c_item.duplicate_group_id,
                        p.title,
                        p.url,
                        p.source_slug,
                        p.source_name,
                        p.authors,
                        p.authors,
                        now,
                        digest_date,
                        p.raw_snippet,
                        p.raw_snippet,
                        p.raw_content,
                        p.raw_content,
                        c_item.extraction_status,
                        next_enrichment_status,
                        c_item.content_quality_score,
                        json.dumps(c_item.merged_metadata),
                        item_id,
                    ),
                )

            for src_link in c_item.sources:
                await conn.execute(
                    """
                    INSERT INTO item_sources (item_id, source_slug, source_name, url, title, relationship, discovered_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(item_id, url) DO UPDATE SET
                        title = excluded.title,
                        relationship = CASE
                            WHEN item_sources.relationship = 'primary' THEN 'primary'
                            ELSE excluded.relationship
                        END
                    """,
                    (
                        item_id,
                        src_link.source_slug,
                        src_link.source_name,
                        src_link.url,
                        src_link.title,
                        src_link.relationship,
                        now,
                    ),
                )
            persisted_count += 1

        await conn.commit()

    return persisted_count


async def run_ingestion(
    db: Database,
    settings: Settings | None = None,
    *,
    http_client: httpx.AsyncClient | None = None,
    trigger_type: str = "manual",
    lock_owner: str = "api",
    digest_date: str | None = None,
    preacquired_run_id: int | None = None,
    run_enrichment: bool = True,
    force_reenrich: bool = False,
) -> tuple[bool, int]:
    """Execute ingestion + enrichment pipeline under a DB-backed refresh lock.

    Returns (started_new_run, run_id).
    """
    cfg = settings or get_settings()
    target_date = digest_date or current_digest_date(cfg)
    if preacquired_run_id is not None:
        run_id = preacquired_run_id
    else:
        acquired, run_id = await db.acquire_refresh_lock(
            target_date,
            trigger_type=trigger_type,
            lock_owner=lock_owner,
        )
        if not acquired:
            return (False, run_id)

    errors: list[str] = []
    total_fetched = 0
    total_clustered = 0
    total_enriched = 0
    status = "completed"

    try:
        async with db.connect() as conn:
            cursor = await conn.execute(
                "SELECT id, slug, name, source_type, url, category FROM sources WHERE enabled = 1 ORDER BY id"
            )
            enabled_sources = [dict(row) for row in await cursor.fetchall()]

        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(cfg.fetch_timeout_seconds),
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
        )

        try:
            results = await asyncio.gather(
                *(fetch_source_items(client, src, cfg) for src in enabled_sources),
                return_exceptions=True,
            )

            all_raw: list[RawFetchedItem] = []
            now = utc_now_iso()
            async with db.connect() as conn:
                for src, res in zip(enabled_sources, results, strict=True):
                    if isinstance(res, Exception):
                        err_msg = f"{src['slug']}: {type(res).__name__}: {res}"
                        errors.append(err_msg)
                        logger.warning("Source fetch failed: %s", err_msg)
                        await conn.execute(
                            """
                            UPDATE sources
                            SET last_fetched_at = ?,
                                consecutive_failures = consecutive_failures + 1,
                                last_error = ?
                            WHERE id = ?
                            """,
                            (now, str(res)[:500], src["id"]),
                        )
                    else:
                        all_raw.extend(res)
                        await conn.execute(
                            """
                            UPDATE sources
                            SET last_fetched_at = ?,
                                last_success_at = ?,
                                consecutive_failures = 0,
                                last_error = NULL
                            WHERE id = ?
                            """,
                            (now, now, src["id"]),
                        )
                await conn.commit()

            total_fetched = len(all_raw)
            if not all_raw and enabled_sources and len(errors) == len(enabled_sources):
                status = "failed"
            else:
                if errors:
                    status = "partial"
                pre_deduped = pre_dedup_exact_urls(all_raw)
                await extract_full_text_for_items(client, pre_deduped, cfg)
                clustered = cluster_and_deduplicate(pre_deduped, already_pre_deduped=True)
                total_clustered = await _persist_clustered_items(db, clustered, target_date)
                if run_enrichment and total_clustered > 0:
                    enrich_summary = await enrich_pending_items(
                        db,
                        cfg,
                        digest_run_id=run_id,
                        digest_date=target_date,
                        http_client=http_client,
                        force_reenrich=force_reenrich,
                    )
                    total_enriched = enrich_summary.items_processed
                if total_clustered > 0:
                    from app.export.epub_builder import archive_daily_editions

                    await archive_daily_editions(db, cfg, digest_date=target_date)
        finally:
            if owns_client:
                await client.aclose()

    except Exception as exc:
        logger.exception("Ingestion run %s crashed", run_id)
        errors.append(f"pipeline: {type(exc).__name__}: {exc}")
        status = "failed"
    finally:
        await db.finish_refresh_run(
            run_id=run_id,
            status=status,
            items_fetched=total_fetched,
            items_clustered=total_clustered,
            items_enriched=total_enriched,
            errors=errors,
        )

    return (True, run_id)


def _row_to_item_out(row: Any, related_sources: list[ItemSourceOut]) -> ItemOut:
    metadata = json.loads(row["metadata_json"] or "{}")
    interview_brief = metadata.get("interview_brief") or {}
    return ItemOut(
        id=int(row["id"]),
        external_id=row["external_id"],
        canonical_url=row["canonical_url"],
        content_hash=row["content_hash"],
        duplicate_group_id=row["duplicate_group_id"],
        item_type=row["item_type"],
        title=row["title"],
        url=row["url"],
        source_slug=row["source_slug"],
        source_name=row["source_name"],
        authors=row["authors"],
        published_at=row["published_at"],
        fetched_at=row["fetched_at"],
        digest_date=row["digest_date"],
        raw_snippet=row["raw_snippet"],
        raw_content=row["raw_content"],
        extraction_status=row["extraction_status"],
        enrichment_status=row["enrichment_status"],
        content_quality_score=float(row["content_quality_score"]),
        summary_short=row["summary_short"],
        summary_detailed=json.loads(row["summary_detailed_json"] or "{}"),
        topics=json.loads(row["topics_json"] or "[]"),
        metadata=metadata,
        importance_score=float(row["importance_score"]),
        interview_score=float(row["interview_score"]),
        score_source=row["score_source"],
        rubric=json.loads(row["rubric_json"] or "{}"),
        interview_tracks=json.loads(row["interview_tracks_json"] or "[]"),
        enrichment_mode=row["enrichment_mode"],
        last_enriched_at=row["last_enriched_at"],
        is_bookmarked=bool(row["is_bookmarked"]),
        is_read=bool(row["is_read"]),
        why_interviewers_care=str(interview_brief.get("why_interviewers_care") or ""),
        key_concepts=list(interview_brief.get("key_concepts") or []),
        system_design_angle=str(interview_brief.get("system_design_angle") or ""),
        related_sources=related_sources,
    )


async def query_digest(
    db: Database,
    settings: Settings,
    *,
    date: str | None = None,
    section: str = "all",
    track: str | None = None,
    topic: str | None = None,
    q: str | None = None,
    bookmarked: bool | None = None,
    limit: int = 100,
    offset: int = 0,
) -> DigestResponse:
    """Query consolidated digest items and counts for a given date."""
    async with db.connect() as conn:
        target_date = date
        if not target_date:
            cur = await conn.execute("SELECT digest_date FROM items ORDER BY digest_date DESC LIMIT 1")
            latest = await cur.fetchone()
            target_date = latest["digest_date"] if latest else current_digest_date(settings)

        cur = await conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN item_type = 'news' THEN 1 ELSE 0 END) AS news,
                SUM(CASE WHEN item_type = 'paper' THEN 1 ELSE 0 END) AS papers,
                SUM(CASE WHEN item_type = 'repo' THEN 1 ELSE 0 END) AS repos,
                SUM(CASE WHEN interview_score >= 6.0 THEN 1 ELSE 0 END) AS interview,
                SUM(CASE WHEN is_bookmarked = 1 THEN 1 ELSE 0 END) AS bookmarked
            FROM items
            WHERE digest_date = ?
            """,
            (target_date,),
        )
        c_row = await cur.fetchone()
        counts = DigestCounts(
            total=int(c_row["total"] or 0),
            news=int(c_row["news"] or 0),
            papers=int(c_row["papers"] or 0),
            repos=int(c_row["repos"] or 0),
            interview=int(c_row["interview"] or 0),
            bookmarked=int(c_row["bookmarked"] or 0),
        )

        clauses = ["digest_date = ?"]
        params: list[Any] = [target_date]

        if section == "news":
            clauses.append("item_type = 'news'")
        elif section == "papers":
            clauses.append("item_type = 'paper'")
        elif section == "repos":
            clauses.append("item_type = 'repo'")
        elif section == "interview":
            clauses.append("interview_score >= 6.0")

        if bookmarked is True:
            clauses.append("is_bookmarked = 1")

        if q and q.strip():
            like = f"%{q.strip()}%"
            clauses.append("(title LIKE ? OR raw_snippet LIKE ? OR summary_short LIKE ?)")
            params.extend([like, like, like])

        where_sql = " AND ".join(clauses)
        cur = await conn.execute(
            f"""
            SELECT * FROM items
            WHERE {where_sql}
            ORDER BY importance_score DESC, content_quality_score DESC, published_at DESC
            """,
            params,
        )
        rows = await cur.fetchall()

        if track or topic:
            filtered_rows = []
            for r in rows:
                if track and track not in json.loads(r["interview_tracks_json"] or "[]"):
                    continue
                if topic:
                    topics_list = [t.lower() for t in json.loads(r["topics_json"] or "[]")]
                    if topic.strip().lower() not in topics_list:
                        continue
                filtered_rows.append(r)
            rows = filtered_rows

        rows = rows[offset : offset + limit]

        item_ids = [int(r["id"]) for r in rows]
        sources_map: dict[int, list[ItemSourceOut]] = {iid: [] for iid in item_ids}
        if item_ids:
            placeholders = ",".join("?" for _ in item_ids)
            s_cur = await conn.execute(
                f"SELECT * FROM item_sources WHERE item_id IN ({placeholders}) ORDER BY id ASC",
                item_ids,
            )
            for s_row in await s_cur.fetchall():
                sources_map[int(s_row["item_id"])].append(
                    ItemSourceOut(
                        id=int(s_row["id"]),
                        source_slug=s_row["source_slug"],
                        source_name=s_row["source_name"],
                        url=s_row["url"],
                        title=s_row["title"],
                        relationship=s_row["relationship"],
                        discovered_at=s_row["discovered_at"],
                    )
                )

        items = [_row_to_item_out(r, sources_map.get(int(r["id"]), [])) for r in rows]
        return DigestResponse(digest_date=target_date, counts=counts, items=items)


async def get_item_by_id(db: Database, item_id: int) -> ItemOut | None:
    """Return a single item with related_sources and interview questions."""
    current_iso = utc_now_iso()
    async with db.connect() as conn:
        cur = await conn.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        row = await cur.fetchone()
        if row is None:
            return None
        s_cur = await conn.execute(
            "SELECT * FROM item_sources WHERE item_id = ? ORDER BY id ASC",
            (item_id,),
        )
        related = [
            ItemSourceOut(
                id=int(s["id"]),
                source_slug=s["source_slug"],
                source_name=s["source_name"],
                url=s["url"],
                title=s["title"],
                relationship=s["relationship"],
                discovered_at=s["discovered_at"],
            )
            for s in await s_cur.fetchall()
        ]
        q_cur = await conn.execute(
            """
            SELECT * FROM interview_questions
            WHERE item_id = ?
            ORDER BY CASE level WHEN 'understand' THEN 0 WHEN 'explain' THEN 1 ELSE 2 END, id ASC
            """,
            (item_id,),
        )
        questions = [
            InterviewQuestionOut(
                id=int(qr["id"]),
                item_id=int(qr["item_id"]),
                item_title=row["title"],
                item_type=row["item_type"],
                item_url=row["url"],
                digest_date=row["digest_date"],
                interview_score=float(row["interview_score"] or 0.0),
                enrichment_mode=str(row["enrichment_mode"] or "Deterministic"),
                track=qr["track"],
                level=qr["level"],
                difficulty=qr["difficulty"],
                question_type=qr["question_type"],
                question=qr["question"],
                answer_framework=json.loads(qr["answer_framework_json"] or "[]"),
                follow_up=qr["follow_up"] or "",
                topics=json.loads(qr["topics_json"] or "[]"),
                score_source=qr["score_source"] or "heuristic",
                next_review_at=qr["next_review_at"],
                ease_factor=float(qr["ease_factor"]),
                interval_days=int(qr["interval_days"]),
                repetitions=int(qr["repetitions"]),
                last_practiced_at=qr["last_practiced_at"],
                is_due=(not qr["next_review_at"]) or (qr["next_review_at"] <= current_iso),
            )
            for qr in await q_cur.fetchall()
        ]
        item_out = _row_to_item_out(row, related)
        item_out.questions = questions
        return item_out


async def list_archive_dates(db: Database) -> list[ArchiveDateOut]:
    """Return available digest dates with item counts sorted newest first."""
    async with db.connect() as conn:
        cur = await conn.execute(
            """
            SELECT
                digest_date,
                COUNT(*) AS total,
                SUM(CASE WHEN item_type = 'news' THEN 1 ELSE 0 END) AS news,
                SUM(CASE WHEN item_type = 'paper' THEN 1 ELSE 0 END) AS papers,
                SUM(CASE WHEN item_type = 'repo' THEN 1 ELSE 0 END) AS repos,
                SUM(CASE WHEN interview_score >= 6.0 THEN 1 ELSE 0 END) AS interview
            FROM items
            GROUP BY digest_date
            ORDER BY digest_date DESC
            """
        )
        return [
            ArchiveDateOut(
                digest_date=r["digest_date"],
                total=int(r["total"] or 0),
                news=int(r["news"] or 0),
                papers=int(r["papers"] or 0),
                repos=int(r["repos"] or 0),
                interview=int(r["interview"] or 0),
            )
            for r in await cur.fetchall()
        ]


async def get_run_by_id(db: Database, run_id: int | None = None) -> DigestRunOut | None:
    """Return a specific digest run or the latest run."""
    async with db.connect() as conn:
        if run_id is None:
            cur = await conn.execute("SELECT * FROM digest_runs ORDER BY id DESC LIMIT 1")
        else:
            cur = await conn.execute("SELECT * FROM digest_runs WHERE id = ?", (run_id,))
        row = await cur.fetchone()
        if row is None:
            return None
        return DigestRunOut(
            id=int(row["id"]),
            digest_date=row["digest_date"],
            trigger_type=row["trigger_type"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            status=row["status"],
            lock_owner=row["lock_owner"],
            items_fetched=int(row["items_fetched"]),
            items_clustered=int(row["items_clustered"]),
            items_enriched=int(row["items_enriched"]),
            errors=json.loads(row["error_log_json"] or "[]"),
        )


async def get_enrichment_health(db: Database) -> ProviderHealthOut:
    """Aggregate provider telemetry across enrichment_runs."""
    async with db.connect() as conn:
        cur = await conn.execute(
            """
            SELECT
                COUNT(*) AS total_runs,
                COALESCE(SUM(requests_total), 0) AS requests_total,
                COALESCE(SUM(requests_succeeded), 0) AS requests_succeeded,
                COALESCE(SUM(requests_failed), 0) AS requests_failed,
                COALESCE(SUM(rate_limit_errors), 0) AS rate_limit_errors,
                COALESCE(SUM(invalid_json_errors), 0) AS invalid_json_errors,
                COALESCE(SUM(fallback_count), 0) AS fallback_count,
                COALESCE(SUM(cache_hits), 0) AS cache_hits,
                COALESCE(AVG(NULLIF(avg_latency_ms, 0)), 0.0) AS avg_latency_ms
            FROM enrichment_runs
            """
        )
        agg = await cur.fetchone()
        latest_cur = await conn.execute("SELECT * FROM enrichment_runs ORDER BY id DESC LIMIT 1")
        latest_row = await latest_cur.fetchone()

    req_total = int(agg["requests_total"] or 0)
    req_ok = int(agg["requests_succeeded"] or 0)
    success_rate = round(req_ok / req_total, 4) if req_total > 0 else 1.0

    latest_out = (
        EnrichmentRunOut(
            id=int(latest_row["id"]),
            digest_run_id=int(latest_row["digest_run_id"]),
            provider=latest_row["provider"],
            model=latest_row["model"],
            started_at=latest_row["started_at"],
            finished_at=latest_row["finished_at"],
            requests_total=int(latest_row["requests_total"]),
            requests_succeeded=int(latest_row["requests_succeeded"]),
            requests_failed=int(latest_row["requests_failed"]),
            rate_limit_errors=int(latest_row["rate_limit_errors"]),
            invalid_json_errors=int(latest_row["invalid_json_errors"]),
            fallback_count=int(latest_row["fallback_count"]),
            cache_hits=int(latest_row["cache_hits"]),
            avg_latency_ms=float(latest_row["avg_latency_ms"]),
        )
        if latest_row is not None
        else None
    )

    return ProviderHealthOut(
        total_runs=int(agg["total_runs"] or 0),
        requests_total=req_total,
        requests_succeeded=req_ok,
        requests_failed=int(agg["requests_failed"] or 0),
        success_rate=success_rate,
        rate_limit_errors=int(agg["rate_limit_errors"] or 0),
        invalid_json_errors=int(agg["invalid_json_errors"] or 0),
        fallback_count=int(agg["fallback_count"] or 0),
        cache_hits=int(agg["cache_hits"] or 0),
        avg_latency_ms=round(float(agg["avg_latency_ms"] or 0.0), 2),
        latest_enrichment_run=latest_out,
    )
