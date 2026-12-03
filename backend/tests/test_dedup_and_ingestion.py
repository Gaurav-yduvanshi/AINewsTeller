"""Tests for cross-source story clustering, end-to-end ingestion, source error tracking, and API routes."""

from fastapi.testclient import TestClient
import httpx
import respx

from app.config import Settings
from app.db.database import Database
from app.ingestion.dedup import cluster_and_deduplicate
from app.ingestion.service import query_digest, run_ingestion
from app.main import app
from app.schemas import RawFetchedItem


def test_cluster_merges_arxiv_and_hf_papers() -> None:
    arxiv = RawFetchedItem(
        source_slug="arxiv-ai",
        source_name="arXiv",
        source_category="research",
        item_type="paper",
        title="Hybrid Sparse Attention for Long-Context Agents",
        url="https://arxiv.org/abs/2612.00123",
        canonical_url="https://arxiv.org/abs/2612.00123",
        authors="Alice Researcher",
        published_at="2026-12-03T00:00:00Z",
        raw_snippet="We propose hybrid sparse attention reducing KV cache memory by 52%.",
        raw_content="We propose hybrid sparse attention reducing KV cache memory by 52%.",
        arxiv_id="2612.00123",
        priority_hint=3,
        metadata={"arxiv_id": "2612.00123", "pdf_url": "https://arxiv.org/pdf/2612.00123.pdf"},
    )
    hf = RawFetchedItem(
        source_slug="hf-daily-papers",
        source_name="Hugging Face Daily Papers",
        source_category="research",
        item_type="paper",
        title="Hybrid Sparse Attention for Long-Context Agents",
        url="https://huggingface.co/papers/2612.00123",
        canonical_url="https://arxiv.org/abs/2612.00123",
        published_at="2026-12-03T01:00:00Z",
        raw_snippet="We propose hybrid sparse attention.",
        raw_content="We propose hybrid sparse attention.",
        arxiv_id="2612.00123",
        priority_hint=4,
        metadata={
            "arxiv_id": "2612.00123",
            "hf_url": "https://huggingface.co/papers/2612.00123",
            "hf_upvotes": 94,
            "code_url": "https://github.com/example/hybrid-sparse",
        },
    )

    clustered = cluster_and_deduplicate([arxiv, hf])
    assert len(clustered) == 1
    item = clustered[0]
    assert item.merged_metadata["hf_upvotes"] == 94
    assert item.merged_metadata["pdf_url"] == "https://arxiv.org/pdf/2612.00123.pdf"
    assert item.merged_metadata["code_url"] == "https://github.com/example/hybrid-sparse"
    urls = {s.url for s in item.sources}
    assert "https://arxiv.org/abs/2612.00123" in urls
    assert "https://huggingface.co/papers/2612.00123" in urls
    assert "https://github.com/example/hybrid-sparse" in urls


def test_cluster_consolidates_different_headlines_for_same_announcement() -> None:
    lab_post = RawFetchedItem(
        source_slug="openai-blog",
        source_name="OpenAI News",
        source_category="lab_blog",
        item_type="news",
        title="Introducing GPT-5.2 Mini for Low-Latency Agents",
        url="https://openai.com/index/gpt-5-2-mini",
        canonical_url="https://openai.com/index/gpt-5-2-mini",
        published_at="2026-12-03T01:00:00Z",
        raw_content=(
            "OpenAI released GPT-5.2 Mini today with native tool-use support, 256k context window, "
            "and FP8 inference optimizations cutting enterprise API token pricing by 60 percent "
            "for production agentic workflows and coding benchmarks."
        ),
        priority_hint=2,
    )
    press_post = RawFetchedItem(
        source_slug="techcrunch-ai",
        source_name="TechCrunch AI",
        source_category="news",
        item_type="news",
        title="Big Price Slash Hits Enterprise AI APIs This Morning",
        url="https://techcrunch.com/2026/12/03/big-price-slash-enterprise-ai",
        canonical_url="https://techcrunch.com/2026/12/03/big-price-slash-enterprise-ai",
        published_at="2026-12-03T02:00:00Z",
        raw_content=(
            "OpenAI released GPT-5.2 Mini this morning with native tool-use support, a 256k context window, "
            "and FP8 inference optimizations that cut enterprise API token pricing by 60 percent "
            "across agentic workflows and coding benchmarks."
        ),
        priority_hint=0,
    )

    clustered = cluster_and_deduplicate([press_post, lab_post])
    assert len(clustered) == 1
    assert clustered[0].primary.source_slug == "openai-blog"
    assert len(clustered[0].sources) == 2
    assert any(s.relationship == "related_coverage" and s.source_slug == "techcrunch-ai" for s in clustered[0].sources)
    assert clustered[0].merged_metadata["related_headlines"] == [
        "TechCrunch AI: Big Price Slash Hits Enterprise AI APIs This Morning"
    ]


@respx.mock
async def test_end_to_end_ingestion_preserves_cache_and_tracks_source_errors(
    test_db: Database, test_settings: Settings
) -> None:
    # Enable only 3 sources for deterministic fast integration test
    async with test_db.connect() as conn:
        await conn.execute("UPDATE sources SET enabled = 0")
        await conn.execute(
            "UPDATE sources SET enabled = 1 WHERE slug IN ('openai-blog', 'techcrunch-ai', 'arxiv-ai')"
        )
        await conn.commit()

    openai_rss = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>OpenAI</title>
    <item><title>Introducing Nemotron-Scale Eval</title><link>https://openai.com/evals</link>
    <pubDate>Thu, 03 Dec 2026 01:00:00 GMT</pubDate>
    <description>OpenAI launched an open agent evaluation suite for multi-step reasoning benchmarks and latency profiling.</description>
    </item></channel></rss>"""

    arxiv_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom"><entry>
      <id>http://arxiv.org/abs/2612.00999v1</id>
      <published>2026-12-03T00:00:00Z</published>
      <title>Verifier-Guided Speculative Decoding</title>
      <summary>We improve speculative decoding throughput by 1.9x on Llama architectures using verifier trees.</summary>
      <author><name>Jane Doe</name></author>
      <category term="cs.CL"/>
    </entry></feed>"""

    respx.get("https://openai.com/news/rss.xml").mock(return_value=httpx.Response(200, content=openai_rss))
    respx.get("https://openai.com/evals").mock(
        return_value=httpx.Response(
            200,
            text="<html><body><article><p>OpenAI launched an open agent evaluation suite for multi-step reasoning benchmarks and latency profiling across production deployments. "
            "The benchmark suite measures tool accuracy, KV-cache overhead, and failure recovery under realistic enterprise workloads.</p></article></body></html>",
            headers={"content-type": "text/html"},
        )
    )
    # Simulate one source failing (TechCrunch 503) — pipeline must finish 'partial' without crashing
    respx.get("https://techcrunch.com/category/artificial-intelligence/feed/").mock(
        return_value=httpx.Response(503)
    )
    respx.get(url__startswith="https://export.arxiv.org/api/query").mock(
        return_value=httpx.Response(200, text=arxiv_xml)
    )

    async with httpx.AsyncClient() as client:
        started, run_id = await run_ingestion(
            test_db, test_settings, http_client=client, digest_date="2026-12-03"
        )
        assert started is True

    digest = await query_digest(test_db, test_settings, date="2026-12-03")
    assert digest.counts.total == 2
    assert digest.counts.news == 1
    assert digest.counts.papers == 1

    # Verify source error tracking & recovery
    async with test_db.connect() as conn:
        cur = await conn.execute(
            "SELECT consecutive_failures, last_error FROM sources WHERE slug = 'techcrunch-ai'"
        )
        tc = await cur.fetchone()
        assert tc["consecutive_failures"] == 1
        assert tc["last_error"] is not None

        cur_run = await conn.execute("SELECT status FROM digest_runs WHERE id = ?", (run_id,))
        assert (await cur_run.fetchone())["status"] == "partial"

        # Simulate item already enriched -> second run with identical content_hash marks 'cached'
        await conn.execute("UPDATE items SET enrichment_status = 'enriched'")
        await conn.commit()

    async with httpx.AsyncClient() as client:
        started2, _ = await run_ingestion(
            test_db, test_settings, http_client=client, digest_date="2026-12-03"
        )
        assert started2 is True

    digest2 = await query_digest(test_db, test_settings, date="2026-12-03")
    assert all(item.enrichment_status == "cached" for item in digest2.items)


def test_api_endpoints_and_bookmark_toggle(test_settings: Settings) -> None:
    with TestClient(app) as client:
        health_res = client.get("/api/health")
        assert health_res.status_code == 200
        body = health_res.json()
        assert body["status"] == "ok"
        assert body["timezone"] == "Asia/Kolkata"
        assert body["active_provider"] == "deterministic"

        sources_res = client.get("/api/sources")
        assert sources_res.status_code == 200
        sources = sources_res.json()
        assert len(sources) >= 10

        first_id = sources[0]["id"]
        patch_src = client.patch(f"/api/sources/{first_id}", json={"enabled": False})
        assert patch_src.status_code == 200
        assert patch_src.json()["enabled"] is False

        digest_res = client.get("/api/digest")
        assert digest_res.status_code == 200
        assert digest_res.json()["counts"]["total"] == 0
