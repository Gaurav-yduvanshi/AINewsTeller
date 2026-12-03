"""Enrichment pipeline orchestrating content-hash caching, LLM budgets, fallback, and telemetry."""

import asyncio
from dataclasses import dataclass
import json
import logging
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.db.database import Database, utc_now_iso
from app.enrichment.deterministic import enrich_item_deterministic
from app.enrichment.llm_providers import BaseLLMProvider, create_llm_provider
from app.enrichment.schemas import UnifiedEnrichmentResult

logger = logging.getLogger(__name__)


@dataclass
class EnrichmentPipelineSummary:
    enrichment_run_id: int
    provider: str
    model: str
    items_processed: int
    requests_total: int
    requests_succeeded: int
    requests_failed: int
    rate_limit_errors: int
    invalid_json_errors: int
    fallback_count: int
    cache_hits: int
    avg_latency_ms: float


async def _find_cached_by_content_hash(
    conn: Any,
    content_hash: str,
    exclude_item_id: int,
) -> dict[str, Any] | None:
    """Look up an already-enriched item sharing the exact same content_hash."""
    cur = await conn.execute(
        """
        SELECT id, summary_short, summary_detailed_json, topics_json, metadata_json,
               importance_score, interview_score, score_source, rubric_json,
               interview_tracks_json, enrichment_mode
        FROM items
        WHERE content_hash = ?
          AND id != ?
          AND enrichment_status IN ('enriched', 'cached')
        ORDER BY last_enriched_at DESC
        LIMIT 1
        """,
        (content_hash, exclude_item_id),
    )
    row = await cur.fetchone()
    return dict(row) if row is not None else None


async def _save_enrichment_to_db(
    db: Database,
    item_id: int,
    metadata: dict[str, Any],
    result: UnifiedEnrichmentResult,
    *,
    enrichment_status: str | None = None,
) -> None:
    """Persist enrichment payload and interview questions for an item."""
    now = utc_now_iso()
    updated_meta = dict(metadata)
    updated_meta["interview_brief"] = {
        "why_interviewers_care": result.why_interviewers_care,
        "key_concepts": result.key_concepts,
        "system_design_angle": result.system_design_angle,
    }
    status_val = enrichment_status or result.enrichment_status

    async with db.connect() as conn:
        await conn.execute(
            """
            UPDATE items
            SET summary_short = ?,
                summary_detailed_json = ?,
                topics_json = ?,
                metadata_json = ?,
                importance_score = ?,
                interview_score = ?,
                score_source = ?,
                rubric_json = ?,
                interview_tracks_json = ?,
                enrichment_mode = ?,
                enrichment_status = ?,
                last_enriched_at = ?
            WHERE id = ?
            """,
            (
                result.summary_short,
                json.dumps(result.summary_detailed),
                json.dumps(result.topics),
                json.dumps(updated_meta),
                result.importance_score,
                result.interview_score,
                result.score_source,
                json.dumps(result.rubric),
                json.dumps(result.interview_tracks),
                result.enrichment_mode,
                status_val,
                now,
                item_id,
            ),
        )

        # Preserve any questions already practiced (SM-2 history); replace unpracticed questions cleanly
        await conn.execute(
            "DELETE FROM interview_questions WHERE item_id = ? AND last_practiced_at IS NULL",
            (item_id,),
        )
        cur = await conn.execute(
            "SELECT question FROM interview_questions WHERE item_id = ?",
            (item_id,),
        )
        existing_questions = {r["question"] for r in await cur.fetchall()}

        for q in result.questions:
            if q.question in existing_questions:
                continue
            await conn.execute(
                """
                INSERT INTO interview_questions (
                    item_id, track, level, difficulty, question_type,
                    question, answer_framework_json, follow_up, topics_json, score_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    q.track,
                    q.level,
                    q.difficulty,
                    q.question_type,
                    q.question,
                    json.dumps(q.answer_framework),
                    q.follow_up,
                    json.dumps(result.topics),
                    result.score_source,
                ),
            )
        await conn.commit()


async def enrich_pending_items(
    db: Database,
    settings: Settings | None = None,
    *,
    digest_run_id: int,
    digest_date: str,
    http_client: httpx.AsyncClient | None = None,
    force_reenrich: bool = False,
    backoff_base_seconds: float = 1.0,
) -> EnrichmentPipelineSummary:
    """Enrich pending items for digest_date using LLM provider or deterministic fallback."""
    cfg = settings or get_settings()
    provider_name, model_name = cfg.resolve_active_provider()
    started_at = utc_now_iso()

    async with db.connect() as conn:
        if force_reenrich:
            cur = await conn.execute(
                """
                SELECT * FROM items
                WHERE digest_date = ?
                ORDER BY content_quality_score DESC, id ASC
                """,
                (digest_date,),
            )
            pending_rows = [dict(r) for r in await cur.fetchall()]
            cache_hits = 0
        else:
            c_cur = await conn.execute(
                """
                SELECT COUNT(*) AS c FROM items
                WHERE digest_date = ? AND enrichment_status IN ('enriched', 'cached')
                """,
                (digest_date,),
            )
            cache_hits = int((await c_cur.fetchone())["c"] or 0)

            cur = await conn.execute(
                """
                SELECT * FROM items
                WHERE digest_date = ?
                  AND enrichment_status IN ('pending', 'failed')
                ORDER BY content_quality_score DESC,
                         CASE WHEN item_type = 'paper' THEN 0 ELSE 1 END,
                         id ASC
                """,
                (digest_date,),
            )
            pending_rows = [dict(r) for r in await cur.fetchall()]

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=httpx.Timeout(cfg.llm_timeout_seconds))

    fallback_count = 0
    items_processed = 0
    llm_provider: BaseLLMProvider | None = None

    try:
        llm_provider = create_llm_provider(
            cfg,
            client,
            backoff_base_seconds=backoff_base_seconds,
        )

        # Check cross-item content_hash cache before calling LLM
        rows_to_enrich: list[dict[str, Any]] = []
        if not force_reenrich:
            async with db.connect() as conn:
                for row in pending_rows:
                    cached_src = await _find_cached_by_content_hash(
                        conn, row["content_hash"], int(row["id"])
                    )
                    if cached_src is not None:
                        cache_hits += 1
                        await conn.execute(
                            """
                            UPDATE items
                            SET summary_short = ?,
                                summary_detailed_json = ?,
                                topics_json = ?,
                                metadata_json = ?,
                                importance_score = ?,
                                interview_score = ?,
                                score_source = ?,
                                rubric_json = ?,
                                interview_tracks_json = ?,
                                enrichment_mode = ?,
                                enrichment_status = 'cached',
                                last_enriched_at = ?
                            WHERE id = ?
                            """,
                            (
                                cached_src["summary_short"],
                                cached_src["summary_detailed_json"],
                                cached_src["topics_json"],
                                cached_src["metadata_json"],
                                cached_src["importance_score"],
                                cached_src["interview_score"],
                                cached_src["score_source"],
                                cached_src["rubric_json"],
                                cached_src["interview_tracks_json"],
                                cached_src["enrichment_mode"],
                                utc_now_iso(),
                                row["id"],
                            ),
                        )
                        items_processed += 1
                    else:
                        rows_to_enrich.append(row)
                await conn.commit()
        else:
            rows_to_enrich = pending_rows

        sem = asyncio.Semaphore(cfg.llm_concurrency)
        budget_lock = asyncio.Lock()
        llm_budget_used = 0
        count_lock = asyncio.Lock()

        async def _process_one(row: dict[str, Any]) -> None:
            nonlocal llm_budget_used, fallback_count, items_processed
            meta = json.loads(row.get("metadata_json") or "{}")

            use_llm = False
            if llm_provider is not None:
                async with budget_lock:
                    if llm_budget_used < cfg.max_llm_requests_per_refresh:
                        llm_budget_used += 1
                        use_llm = True

            result: UnifiedEnrichmentResult
            if use_llm and llm_provider is not None:
                async with sem:
                    try:
                        result = await llm_provider.enrich(row, meta)
                    except Exception as exc:
                        logger.warning(
                            "LLM enrichment failed for item %s (%s); falling back deterministically: %s",
                            row["id"],
                            row["title"],
                            exc,
                        )
                        result = enrich_item_deterministic(row, meta)
                        async with count_lock:
                            fallback_count += 1
            else:
                result = enrich_item_deterministic(row, meta)
                async with count_lock:
                    fallback_count += 1

            await _save_enrichment_to_db(db, int(row["id"]), meta, result)
            async with count_lock:
                items_processed += 1

        await asyncio.gather(*(_process_one(r) for r in rows_to_enrich))
    finally:
        if owns_client:
            await client.aclose()

    tel = llm_provider.telemetry if llm_provider is not None else None
    req_total = tel.requests_total if tel else 0
    req_ok = tel.requests_succeeded if tel else 0
    req_fail = tel.requests_failed if tel else 0
    rate_errs = tel.rate_limit_errors if tel else 0
    json_errs = tel.invalid_json_errors if tel else 0
    avg_ms = tel.avg_latency_ms if tel else 0.0
    finished_at = utc_now_iso()

    async with db.connect() as conn:
        cur = await conn.execute(
            """
            INSERT INTO enrichment_runs (
                digest_run_id, provider, model, started_at, finished_at,
                requests_total, requests_succeeded, requests_failed,
                rate_limit_errors, invalid_json_errors, fallback_count,
                cache_hits, avg_latency_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                digest_run_id,
                provider_name,
                model_name,
                started_at,
                finished_at,
                req_total,
                req_ok,
                req_fail,
                rate_errs,
                json_errs,
                fallback_count,
                cache_hits,
                avg_ms,
            ),
        )
        enrichment_run_id = int(cur.lastrowid)
        await conn.commit()

    return EnrichmentPipelineSummary(
        enrichment_run_id=enrichment_run_id,
        provider=provider_name,
        model=model_name,
        items_processed=items_processed,
        requests_total=req_total,
        requests_succeeded=req_ok,
        requests_failed=req_fail,
        rate_limit_errors=rate_errs,
        invalid_json_errors=json_errs,
        fallback_count=fallback_count,
        cache_hits=cache_hits,
        avg_latency_ms=avg_ms,
    )
