"""Tests for Phase 3 Interview Prep Radar: SM-2, Daily Challenge, analytics, and API routes."""

from datetime import datetime, timedelta, timezone
import json

from fastapi.testclient import TestClient

from app.config import Settings
from app.db.database import Database
from app.enrichment.interview_engine import (
    compute_sm2_schedule,
    get_daily_challenge,
    get_interview_analytics,
    get_interview_radar,
    list_interview_questions,
    record_practice_session,
)
from app.main import app


def test_sm2_schedule_progression_and_reset() -> None:
    base_now = datetime(2026, 12, 3, 2, 0, tzinfo=timezone.utc)

    # 1st good recall -> 1 day
    next_iso, ease1, iv1, reps1 = compute_sm2_schedule(
        confidence_rating=4, repetitions=0, interval_days=0, ease_factor=2.5, now=base_now
    )
    assert iv1 == 1
    assert reps1 == 1
    assert next_iso.startswith("2026-12-04")

    # 2nd good recall -> 6 days
    _, ease2, iv2, reps2 = compute_sm2_schedule(
        confidence_rating=5, repetitions=reps1, interval_days=iv1, ease_factor=ease1, now=base_now
    )
    assert iv2 == 6
    assert reps2 == 2
    assert ease2 > ease1

    # 3rd good recall -> interval * ease_factor
    _, ease3, iv3, reps3 = compute_sm2_schedule(
        confidence_rating=4, repetitions=reps2, interval_days=iv2, ease_factor=ease2, now=base_now
    )
    assert iv3 >= 14
    assert reps3 == 3

    # Struggle / blackout (<3) -> resets repetitions to 0 and interval to 1
    _, ease4, iv4, reps4 = compute_sm2_schedule(
        confidence_rating=2, repetitions=reps3, interval_days=iv3, ease_factor=ease3, now=base_now
    )
    assert reps4 == 0
    assert iv4 == 1
    assert ease4 < ease3


async def _seed_interview_fixture(db: Database) -> list[int]:
    async with db.connect() as conn:
        await conn.execute(
            """
            INSERT INTO items (
                external_id, canonical_url, content_hash, duplicate_group_id,
                item_type, title, url, source_slug, source_name,
                published_at, fetched_at, digest_date, summary_short,
                topics_json, metadata_json, importance_score, interview_score,
                score_source, rubric_json, interview_tracks_json,
                enrichment_mode, enrichment_status
            ) VALUES
            (
                'p3-1', 'https://example.com/rag', 'h1', 'g1',
                'paper', 'Hybrid RAG with pgvector', 'https://example.com/rag', 'arxiv-ai', 'arXiv',
                '2026-12-03T01:00:00Z', '2026-12-03T01:05:00Z', '2026-12-03', 'Hybrid RAG summary',
                '["RAG", "Inference & Serving"]',
                '{"interview_brief": {"why_interviewers_care": "Core RAG pattern", "key_concepts": ["Hybrid Search", "pgvector"], "system_design_angle": "Two-stage retrieval"}}',
                8.5, 8.9, 'llm',
                '{"technical_depth": 9, "industry_relevance": 9, "interview_applicability": 9, "novelty": 8, "implementation_relevance": 9}',
                '["applied_ml", "system_design"]', 'NVIDIA Nemotron', 'enriched'
            ),
            (
                'p3-2', 'https://example.com/moe', 'h2', 'g2',
                'news', 'Nemotron MoE Release', 'https://example.com/moe', 'nvidia-ai-blog', 'NVIDIA',
                '2026-12-03T02:00:00Z', '2026-12-03T02:05:00Z', '2026-12-03', 'MoE release summary',
                '["Architectures", "Industry & Policy"]',
                '{"interview_brief": {"why_interviewers_care": "MoE latency vs VRAM", "key_concepts": ["Mixture of Experts (MoE)"], "system_design_angle": "Expert parallelism"}}',
                9.0, 8.2, 'llm',
                '{"technical_depth": 8, "industry_relevance": 9, "interview_applicability": 8, "novelty": 8, "implementation_relevance": 8}',
                '["research", "industry"]', 'NVIDIA Nemotron', 'enriched'
            )
            """
        )
        cur = await conn.execute("SELECT id FROM items ORDER BY id ASC")
        item_ids = [int(r["id"]) for r in await cur.fetchall()]
        item1, item2 = item_ids[0], item_ids[1]

        questions_seed = [
            (item1, "applied_ml", "understand", "Core", "fundamental", "What is hybrid retrieval?", '["BM25 + dense vectors"]', "How is RRF computed?", '["RAG"]', "llm"),
            (item1, "applied_ml", "explain", "Deep Dive", "technical", "Compare bi-encoder vs cross-encoder reranking.", '["Joint attention vs independent embeddings"]', "Latency impact?", '["RAG"]', "llm"),
            (item1, "system_design", "apply", "Staff/Design", "system_design", "Scale hybrid retrieval to 100M docs.", '["Sharded HNSW + inverted index"]', "Index freshness?", '["RAG", "Inference & Serving"]', "llm"),
            (item2, "research", "understand", "Core", "fundamental", "How does MoE routing save FLOPs?", '["Top-k gating activates subset of experts"]', "Load balancing loss?", '["Architectures"]', "llm"),
            (item2, "system_design", "apply", "Staff/Design", "system_design", "Deploy 30B-A3B MoE under tight p99 SLA.", '["Memory bandwidth vs compute bound"]', "Quantization strategy?", '["Architectures"]', "llm"),
            (item2, "industry", "explain", "Deep Dive", "critical_thinking", "Open-weight MoE vs frontier API trade-offs?", '["TCO, data privacy, eval parity"]', "Vendor lock-in?", '["Industry & Policy"]', "llm"),
        ]
        q_ids: list[int] = []
        for row in questions_seed:
            q_cur = await conn.execute(
                """
                INSERT INTO interview_questions (
                    item_id, track, level, difficulty, question_type,
                    question, answer_framework_json, follow_up, topics_json, score_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                row,
            )
            q_ids.append(int(q_cur.lastrowid))
        await conn.commit()
        return q_ids


async def test_challenge_practice_and_analytics(test_db: Database, test_settings: Settings) -> None:
    q_ids = await _seed_interview_fixture(test_db)
    now = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)

    # Filter questions by track, level, and topic
    sys_q = await list_interview_questions(test_db, track="system_design", level="apply")
    assert len(sys_q) == 2
    assert all(q.difficulty == "Staff/Design" for q in sys_q)

    rag_q = await list_interview_questions(test_db, topic="RAG")
    assert len(rag_q) == 3

    # Practice question 1 with low confidence (rating=2 -> weak topic + due in 1 day)
    sess = await record_practice_session(test_db, q_ids[0], confidence_rating=2, notes="Need to review RRF", now=now)
    assert sess is not None
    assert sess.question.interval_days == 1
    assert sess.question.repetitions == 0

    # Practice question 4 with high confidence (rating=5 -> interval 1 day, later simulate overdue)
    sess2 = await record_practice_session(test_db, q_ids[3], confidence_rating=5, now=now - timedelta(days=3))
    assert sess2 is not None

    # Daily challenge returns 5 diverse questions including overdue review
    challenge = await get_daily_challenge(
        test_db, test_settings, date="2026-12-03", size=5, now_iso=now.isoformat()
    )
    assert len(challenge.questions) == 5
    assert challenge.due_included >= 1
    assert any(q.id == q_ids[3] for q in challenge.questions)

    analytics = await get_interview_analytics(test_db, test_settings, now=now)
    assert analytics.total_questions == 6
    assert analytics.practiced_questions == 2
    assert analytics.total_sessions == 2
    assert analytics.streak_days == 1
    assert any(w.topic == "RAG" and "Low confidence" in w.weakness_reason for w in analytics.weak_topics)

    radar = await get_interview_radar(test_db, track="system_design", min_score=8.0)
    assert radar.total == 2
    assert len(radar.items[0].questions) == 3


def test_interview_api_routes_end_to_end(test_settings: Settings) -> None:
    with TestClient(app) as client:
        # Seed synchronously via app DB
        from app.db.database import get_db
        import asyncio

        db = get_db()
        q_ids = asyncio.run(_seed_interview_fixture(db))

        radar_res = client.get("/api/interview/radar?track=applied_ml")
        assert radar_res.status_code == 200
        assert radar_res.json()["total"] == 1
        assert len(radar_res.json()["items"][0]["questions"]) == 3

        item_id = radar_res.json()["items"][0]["item"]["id"]
        item_res = client.get(f"/api/items/{item_id}")
        assert item_res.status_code == 200
        assert len(item_res.json()["questions"]) == 3

        challenge_res = client.get("/api/interview/challenge")
        assert challenge_res.status_code == 200
        assert len(challenge_res.json()["questions"]) == 5

        practice_res = client.post(
            f"/api/interview/questions/{q_ids[0]}/practice",
            json={"confidence_rating": 4, "notes": "Clear explanation"},
        )
        assert practice_res.status_code == 200
        assert practice_res.json()["question"]["repetitions"] == 1

        analytics_res = client.get("/api/interview/analytics")
        assert analytics_res.status_code == 200
        assert analytics_res.json()["total_sessions"] == 1
        assert analytics_res.json()["practiced_questions"] == 1

        archive_res = client.get("/api/archive/dates")
        assert archive_res.status_code == 200
        assert archive_res.json()[0]["digest_date"] == "2026-12-03"

        digest_filtered = client.get("/api/digest?track=applied_ml&topic=RAG")
        assert digest_filtered.status_code == 200
        assert len(digest_filtered.json()["items"]) == 1
