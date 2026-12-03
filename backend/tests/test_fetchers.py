"""Tests for RSS, arXiv, Hugging Face Daily Papers, HN Algolia, GitHub fetchers, and full-text extraction."""

import httpx
import respx

from app.config import Settings
from app.ingestion.fetchers import (
    extract_full_text_for_items,
    fetch_source_items,
    parse_arxiv_xml,
    parse_github_repos,
    parse_hf_daily_papers,
    parse_hn_algolia,
    parse_rss_bytes,
)

SAMPLE_RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>OpenAI News</title>
<item>
  <title>Introducing Speculative Reasoning</title>
  <link>https://openai.com/index/speculative-reasoning/?utm_source=rss</link>
  <pubDate>Thu, 03 Dec 2026 01:00:00 GMT</pubDate>
  <description><![CDATA[<p>A faster inference architecture for reasoning models.</p>]]></description>
</item>
</channel></rss>"""

SAMPLE_ARXIV = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2612.00123v1</id>
    <published>2026-12-03T00:00:00Z</published>
    <title>Hybrid Sparse Attention for Long-Context Agents</title>
    <summary>We propose hybrid sparse attention reducing KV cache memory by 52% while preserving accuracy on RAG benchmarks.</summary>
    <author><name>Alice Researcher</name></author>
    <author><name>Bob Engineer</name></author>
    <link title="pdf" href="http://arxiv.org/pdf/2612.00123v1" rel="related" type="application/pdf"/>
    <category term="cs.LG"/>
    <category term="cs.CL"/>
  </entry>
</feed>"""

SAMPLE_HF_PAPERS = [
    {
        "paper": {
            "id": "2612.00123",
            "title": "Hybrid Sparse Attention for Long-Context Agents",
            "summary": "We propose hybrid sparse attention reducing KV cache memory by 52%.",
            "authors": [{"name": "Alice Researcher"}],
            "upvotes": 87,
            "githubRepo": "https://github.com/example/hybrid-sparse-attn",
            "publishedAt": "2026-12-03T00:00:00.000Z",
        }
    }
]

SAMPLE_HN = {
    "hits": [
        {
            "objectID": "44001122",
            "title": "Show HN: Fast FP8 KV-Cache Engine",
            "url": "https://example.com/fp8-kv-cache",
            "author": "ml_builder",
            "points": 142,
            "num_comments": 39,
            "created_at": "2026-12-03T02:00:00.000Z",
        }
    ]
}

SAMPLE_GITHUB = {
    "items": [
        {
            "full_name": "acme-ai/agent-evals",
            "html_url": "https://github.com/acme-ai/agent-evals",
            "description": "Evaluation harness for tool-using LLM agents and RAG pipelines.",
            "language": "Python",
            "stargazers_count": 2340,
            "forks_count": 190,
            "topics": ["llm", "agents", "evals"],
            "owner": {"login": "acme-ai"},
            "pushed_at": "2026-12-03T01:30:00Z",
        }
    ]
}


def test_parsers_extract_structured_records() -> None:
    rss_items = parse_rss_bytes(SAMPLE_RSS, "openai-blog", "OpenAI News", "lab_blog", 10)
    assert len(rss_items) == 1
    assert rss_items[0].canonical_url == "https://openai.com/index/speculative-reasoning"
    assert rss_items[0].priority_hint == 2

    arxiv_items = parse_arxiv_xml(SAMPLE_ARXIV, "arxiv-ai", "arXiv", 10)
    assert len(arxiv_items) == 1
    assert arxiv_items[0].arxiv_id == "2612.00123"
    assert arxiv_items[0].item_type == "paper"
    assert arxiv_items[0].authors == "Alice Researcher, Bob Engineer"

    hf_items = parse_hf_daily_papers(SAMPLE_HF_PAPERS, "hf-daily-papers", "HF Papers", 10)
    assert len(hf_items) == 1
    assert hf_items[0].metadata["hf_upvotes"] == 87
    assert hf_items[0].metadata["code_url"] == "https://github.com/example/hybrid-sparse-attn"

    hn_items = parse_hn_algolia(SAMPLE_HN, "hacker-news-ai", "HN AI", 10)
    assert len(hn_items) == 1
    assert hn_items[0].metadata["hn_points"] == 142

    gh_items = parse_github_repos(SAMPLE_GITHUB, "github-ai-trending", "GitHub AI", 10)
    assert len(gh_items) == 1
    assert gh_items[0].item_type == "repo"
    assert gh_items[0].metadata["github_stars"] == 2340


@respx.mock
async def test_fetch_source_and_full_text_extraction(test_settings: Settings) -> None:
    respx.get("https://openai.com/news/rss.xml").mock(
        return_value=httpx.Response(200, content=SAMPLE_RSS)
    )
    long_html = """
    <html><body><article>
      <h1>Introducing Speculative Reasoning</h1>
      <p>Today we are sharing a major update to our speculative reasoning pipeline for production inference.
      By pairing a lightweight draft transformer with adaptive token verification, serving latency drops by 2.4x
      without altering output distributions or degrading benchmark accuracy on coding and math evaluations.</p>
      <p>The system integrates seamlessly with paged KV-cache memory managers and supports batched tool calling
      under strict service-level latency targets across multi-GPU clusters.</p>
    </article></body></html>
    """
    respx.get("https://openai.com/index/speculative-reasoning/?utm_source=rss").mock(
        return_value=httpx.Response(200, text=long_html, headers={"content-type": "text/html"})
    )

    async with httpx.AsyncClient() as client:
        items = await fetch_source_items(
            client,
            {
                "slug": "openai-blog",
                "name": "OpenAI News",
                "source_type": "rss",
                "url": "https://openai.com/news/rss.xml",
                "category": "lab_blog",
            },
            test_settings,
        )
        assert len(items) == 1
        await extract_full_text_for_items(client, items, test_settings)
        assert len(items[0].raw_content) >= 250
        assert "speculative reasoning" in items[0].raw_content.lower()
