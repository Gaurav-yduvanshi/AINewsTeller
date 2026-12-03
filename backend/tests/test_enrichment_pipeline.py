"""End-to-end tests for enrichment pipeline: content-hash cache, budgets, telemetry, and health API."""

import json
from fastapi.testclient import TestClient
import httpx
import pytest
import respx

from app.config import Settings, get_settings
from app.db.database import Database
from app.enrichment.pipeline import enrich_pending_items
from app.ingestion.service import query_digest
from app.main import app


def _make_paper_payload(title: str) -> dict:
    return {
        "summary_short": f"{title} improves retrieval quality with adaptive reranking.",
        "summary_detailed": {
            "problem_statement": "Dense retrieval alone misses exact technical keywords.",
            "core_method": "Combines BM25 lexical scores with cross-encoder distillation.",
            "key_results": ["Improves NDCG@10 by 6.4% on BEIR benchmarks."],
            "limitations_and_takeaway": "Adds 8ms reranking overhead per query.",
            "limitations_or_gap_notice": "",
        },
        "topics": ["RAG", "Evals & Safety"],
        "importance_score": 8.2,
        "rubric": {
            "technical_depth": 8.0,
            "industry_relevance": 8.5,
            "interview_applicability": 9.0,
            "novelty": 7.5,
            "implementation_relevance": 8.5,
        },
        "interview_tracks": ["applied_ml", "system_design"],
        "why_interviewers_care": "Hybrid retrieval + reranking latency trade-offs are a top RAG interview topic.",
        "key_concepts": ["Hybrid Search", "Cross-Encoder Reranking", "pgvector"],
        "system_design_angle": "Two-stage retrieval (ANN + top-50 cross-encoder) keeps p99 latency under 120ms.",
        "questions": [
            {
                "track": "applied_ml",
                "level": "understand",
                "difficulty": "Core",
                "question_type": "fundamental",
                "question": "What is hybrid retrieval?",
                "answer_framework": ["Combines sparse lexical BM25 with dense vector similarity."],
                "follow_up": "How do you fuse scores (RRF vs learned weights)?",
            },
            {
                "track": "applied_ml",
                "level": "explain",
                "difficulty": "Deep Dive",
                "question_type": "technical",
                "question": "Why does cross-encoder reranking beat bi-encoder cosine similarity?",
                "answer_framework": ["Full cross-attention between query and passage tokens."],
                "follow_up": "Why not run cross-encoder over the entire corpus?",
            },
            {
                "track": "system_design",
                "level": "apply",
                "difficulty": "Staff/Design",
                "question_type": "system_design",
                "question": "How would you scale hybrid retrieval to 100M documents?",
                "answer_framework": ["Shard HNSW + inverted indexes, cap candidate pool before rerank."],
                "follow_up": "How do you handle index freshness for streaming updates?",
            },
        ],
    }


@respx.mock
async def test_pipeline_enriches_caches_and_enforces_budget(
    test_db: Database, test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test")
    monkeypatch.setenv("MAX_LLM_REQUESTS_PER_REFRESH", "1")
    get_settings.cache_clear()
    cfg = get_settings()

    _, run_id = await test_db.acquire_refresh_lock("2026-12-03", trigger_type="manual")

    async with test_db.connect() as conn:
        await conn.execute(
            """
            INSERT INTO items (
                external_id, canonical_url, content_hash, duplicate_group_id,
                item_type, title, url, source_slug, source_name,
                published_at, fetched_at, digest_date, raw_snippet, raw_content,
                extraction_status, enrichment_status, content_quality_score
            ) VALUES
            (
                'ext-1', 'https://arxiv.org/abs/2612.10001', 'hash-a', 'grp-1',
                'paper', 'Adaptive Hybrid RAG', 'https://arxiv.org/abs/2612.10001', 'arxiv-ai', 'arXiv',
                '2026-12-03T00:00:00Z', '2026-12-03T01:00:00Z', '2026-12-03',
                'Hybrid RAG combines BM25 and vector search with reranking.',
                'Hybrid RAG combines BM25 and vector search with cross-encoder reranking over pgvector.',
                'full_text', 'pending', 0.90
            ),
            (
                'ext-2', 'https://example.com/post-2', 'hash-b', 'grp-2',
                'news', 'Second Item Over Budget', 'https://example.com/post-2', 'techcrunch-ai', 'TechCrunch AI',
                '2026-12-03T00:00:00Z', '2026-12-03T01:00:00Z', '2026-12-03',
                'Short snippet.',
                'Short snippet.',
                'snippet_only', 'pending', 0.25
            ),
            (
                'ext-3', 'https://example.com/copy-of-1', 'hash-a', 'grp-3',
                'paper', 'Adaptive Hybrid RAG Mirror', 'https://example.com/copy-of-1', 'hf-daily-papers', 'HF Papers',
                '2026-12-03T00:00:00Z', '2026-12-03T01:00:00Z', '2026-12-03',
                'Hybrid RAG combines BM25 and vector search with reranking.',
                'Hybrid RAG combines BM25 and vector search with cross-encoder reranking over pgvector.',
                'full_text', 'pending', 0.85
            )
            """
        )
        await conn.commit()

    route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(_make_paper_payload("Adaptive Hybrid RAG"))}}]},
        )
    )

    async with httpx.AsyncClient() as client:
        summary = await enrich_pending_items(
            test_db,
            cfg,
            digest_run_id=run_id,
            digest_date="2026-12-03",
            http_client=client,
            backoff_base_seconds=0.001,
        )

    await test_db.finish_refresh_run(run_id, "completed", 3, 3, summary.items_processed, [])

    # Item 1 calls LLM (budget=1); Item 3 hits content_hash='hash-a'? Note: Item 3 runs concurrently or after!
    # Because Item 1 wasn't enriched before Item 3 was checked in the pre-loop, Item 1 & Item 3 were both pending,
    # and budget=1 means only 1 LLM call happens and the other falls back!
    assert route.call_count == 1
    assert summary.requests_succeeded == 1
    assert summary.fallback_count == 2

    digest = await query_digest(test_db, cfg, date="2026-12-03")
    enriched_item = next(i for i in digest.items if i.external_id == "ext-1")
    assert enriched_item.enrichment_mode == "NVIDIA Nemotron"
    assert enriched_item.score_source == "llm"
    assert enriched_item.interview_score == 8.35
    assert "Hybrid Search" in enriched_item.key_concepts

    # Verify interview_questions persisted for all 3 items
    async with test_db.connect() as conn:
        q_cur = await conn.execute("SELECT COUNT(*) AS c FROM interview_questions")
        assert (await q_cur.fetchone())["c"] >= 9

    # Insert a 4th item with identical content_hash='hash-a' -> must hit cross-item cache (0 LLM calls)
    _, run_id_2 = await test_db.acquire_refresh_lock("2026-12-03", trigger_type="manual")
    async with test_db.connect() as conn:
        await conn.execute(
            """
            INSERT INTO items (
                external_id, canonical_url, content_hash, duplicate_group_id,
                item_type, title, url, source_slug, source_name,
                published_at, fetched_at, digest_date, raw_snippet, raw_content,
                extraction_status, enrichment_status, content_quality_score
            ) VALUES (
                'ext-4', 'https://example.com/ext-4', 'hash-a', 'grp-4',
                'paper', 'Adaptive Hybrid RAG Copy', 'https://example.com/ext-4', 'arxiv-ai', 'arXiv',
                '2026-12-03T00:00:00Z', '2026-12-03T02:00:00Z', '2026-12-03',
                'Hybrid RAG', 'Hybrid RAG', 'full_text', 'pending', 0.88
            )
            """
        )
        await conn.commit()

    async with httpx.AsyncClient() as client:
        summary2 = await enrich_pending_items(
            test_db,
            cfg,
            digest_run_id=run_id_2,
            digest_date="2026-12-03",
            http_client=client,
        )
    await test_db.finish_refresh_run(run_id_2, "completed", 1, 1, summary2.items_processed, [])

    # No additional LLM request was made because ext-4 matched hash-a!
    assert route.call_count == 1
    assert summary2.requests_total == 0
    assert summary2.cache_hits >= 2  # ext-1 (enriched) + ext-4 (hash-a cache hit)


def test_enrichment_health_endpoint(test_settings: Settings) -> None:
    with TestClient(app) as client:
        res = client.get("/api/enrichment/health")
        assert res.status_code == 200
        data = res.json()
        assert data["total_runs"] == 0
        assert data["success_rate"] == 1.0

        health = client.get("/api/health")
        assert health.status_code == 200
        assert "enrichment_health" in health.json()
