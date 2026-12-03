"""Start FastAPI serving frontend/dist with seeded test data for Playwright E2E."""

import asyncio
import os
from pathlib import Path
import tempfile

import uvicorn

TMP_DIR = Path(tempfile.mkdtemp(prefix="ainews_e2e_"))
DB_PATH = TMP_DIR / "e2e.db"
os.environ["AINEWS_DB_PATH"] = str(DB_PATH)
os.environ["TIMEZONE"] = "Asia/Kolkata"
os.environ["LLM_PROVIDER"] = "deterministic"

from app.db.database import Database  # noqa: E402
from app.ingestion.sources_registry import seed_default_sources  # noqa: E402
from app.main import app  # noqa: E402


async def seed() -> None:
    db = Database(DB_PATH)
    await db.initialize()
    async with db.connect() as conn:
        await seed_default_sources(conn)
        await conn.execute(
            """
            INSERT INTO items (
                external_id, canonical_url, content_hash, duplicate_group_id,
                item_type, title, url, source_slug, source_name, authors,
                published_at, fetched_at, digest_date, raw_snippet, raw_content,
                extraction_status, enrichment_status, content_quality_score,
                summary_short, summary_detailed_json, topics_json, metadata_json,
                importance_score, interview_score, score_source, rubric_json,
                interview_tracks_json, enrichment_mode
            ) VALUES
            (
                'e2e-news-1', 'https://blogs.nvidia.com/nemotron-35', 'h-n1', 'g-n1',
                'news', 'NVIDIA Releases Nemotron 3.5 Lightning MoE',
                'https://blogs.nvidia.com/nemotron-35', 'nvidia-ai-blog', 'NVIDIA AI Blog', '',
                '2026-12-03T01:00:00Z', '2026-12-03T02:00:00Z', '2026-12-03',
                'MoE model with 3B active parameters.',
                'MoE model activating 3B parameters per token with JSON Schema output.',
                'full_text', 'enriched', 0.92,
                'NVIDIA introduced Nemotron 3.5 Lightning (30B total, 3B active) with native structured outputs.',
                '{"what_happened": "NVIDIA released Nemotron 3.5 Lightning.", "technical_details": ["3B active MoE parameters", "JSON Schema constrained generation"], "why_it_matters": "Lowers agent inference latency."}',
                '["Agents", "Inference & Serving"]',
                '{"interview_brief": {"why_interviewers_care": "Tests sparse MoE latency vs VRAM trade-offs.", "key_concepts": ["Mixture of Experts (MoE)", "Structured Outputs"], "system_design_angle": "Compare VRAM residency vs per-token FLOPs."}}',
                9.2, 8.8, 'llm',
                '{"technical_depth": 9.0, "industry_relevance": 9.0, "interview_applicability": 9.0, "novelty": 8.0, "implementation_relevance": 8.5}',
                '["applied_ml", "system_design"]', 'NVIDIA Nemotron'
            ),
            (
                'e2e-paper-1', 'https://arxiv.org/abs/2612.00555', 'h-p1', 'g-p1',
                'paper', 'Adaptive Hybrid RAG with Cross-Encoder Distillation',
                'https://arxiv.org/abs/2612.00555', 'arxiv-ai', 'arXiv', 'Alice Researcher, Bob Engineer',
                '2026-12-03T00:30:00Z', '2026-12-03T02:00:00Z', '2026-12-03',
                'Hybrid retrieval combining BM25 and dense vectors.',
                'Hybrid retrieval combining BM25 and pgvector with distilled reranking.',
                'full_text', 'enriched', 0.90,
                'Combines BM25 lexical matching with distilled cross-encoder reranking.',
                '{"problem_statement": "Dense embeddings miss exact identifiers.", "core_method": "Two-stage BM25 + distilled reranker.", "key_results": ["+6.4% NDCG@10 on BEIR"], "limitations_and_takeaway": "Adds 8ms rerank latency."}',
                '["RAG"]',
                '{"arxiv_id": "2612.00555", "pdf_url": "https://arxiv.org/pdf/2612.00555.pdf", "code_url": "https://github.com/example/hybrid-rag", "hf_upvotes": 78, "interview_brief": {"why_interviewers_care": "Classic hybrid retrieval architecture.", "key_concepts": ["Hybrid Search", "pgvector"], "system_design_angle": "Cap candidate pool before cross-encoder."}}',
                8.5, 8.4, 'llm',
                '{"technical_depth": 8.5, "industry_relevance": 8.0, "interview_applicability": 9.0, "novelty": 8.0, "implementation_relevance": 8.5}',
                '["applied_ml", "research"]', 'NVIDIA Nemotron'
            ),
            (
                'e2e-repo-1', 'https://github.com/acme/kv-router', 'h-r1', 'g-r1',
                'repo', 'acme/kv-router',
                'https://github.com/acme/kv-router', 'github-ai-trending', 'GitHub AI Repositories', 'acme',
                '2026-12-03T01:00:00Z', '2026-12-03T02:00:00Z', '2026-12-03',
                'Prefix-aware KV cache router for vLLM.',
                'Prefix-aware KV cache router for vLLM.',
                'full_text', 'fallback', 0.72,
                'Prefix-aware KV cache router for multi-replica vLLM clusters.',
                '{"what_it_does": "Routes requests by prefix hash to maximize KV cache hits.", "technical_highlights": ["Consistent prefix hashing"], "practical_use_cases": "Multi-turn agent serving"}',
                '["Inference & Serving"]',
                '{"github_stars": 1420, "language": "Python", "interview_brief": {"why_interviewers_care": "Tests KV-cache affinity routing.", "key_concepts": ["KV Cache", "vLLM"], "system_design_angle": "Balance cache affinity vs replica load."}}',
                7.5, 7.6, 'heuristic',
                '{"technical_depth": 7.5, "industry_relevance": 7.5, "interview_applicability": 8.0, "novelty": 7.0, "implementation_relevance": 8.5}',
                '["system_design"]', 'Deterministic'
            )
            """
        )
        cur = await conn.execute("SELECT id, external_id FROM items ORDER BY id ASC")
        id_map = {r["external_id"]: int(r["id"]) for r in await cur.fetchall()}

        await conn.execute(
            """
            INSERT INTO item_sources (item_id, source_slug, source_name, url, title, relationship, discovered_at)
            VALUES
            (?, 'nvidia-ai-blog', 'NVIDIA AI Blog', 'https://blogs.nvidia.com/nemotron-35', 'NVIDIA Releases Nemotron 3.5 Lightning MoE', 'primary', '2026-12-03T02:00:00Z'),
            (?, 'techcrunch-ai', 'TechCrunch AI', 'https://techcrunch.com/nemotron-35', 'NVIDIA Cuts Agent Latency with Nemotron 3.5', 'related_coverage', '2026-12-03T02:00:00Z')
            """,
            (id_map["e2e-news-1"], id_map["e2e-news-1"]),
        )

        qs = [
            (id_map["e2e-news-1"], "applied_ml", "understand", "Core", "fundamental", "Why does Nemotron 3.5 MoE reduce latency per token?", '["Only 3B active parameters run per token"]', "What is the VRAM cost?", '["Inference & Serving"]', "llm"),
            (id_map["e2e-news-1"], "system_design", "apply", "Staff/Design", "system_design", "How would you serve 30B-A3B MoE under tight p99 SLAs?", '["Use tensor/expert parallelism and paged KV cache"]', "How do you batch requests?", '["Inference & Serving"]', "llm"),
            (id_map["e2e-paper-1"], "applied_ml", "explain", "Deep Dive", "technical", "Why pair BM25 with cross-encoder reranking?", '["Lexical precision + cross-attention semantic ranking"]', "When does BM25 fail?", '["RAG"]', "llm"),
        ]
        for q in qs:
            await conn.execute(
                """
                INSERT INTO interview_questions (
                    item_id, track, level, difficulty, question_type,
                    question, answer_framework_json, follow_up, topics_json, score_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                q,
            )
        await conn.commit()


if __name__ == "__main__":
    asyncio.run(seed())
    uvicorn.run(app, host="127.0.0.1", port=8173, log_level="warning")
