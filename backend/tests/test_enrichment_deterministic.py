"""Tests for taxonomy, 5-dimension rubric scoring, and honest deterministic fallback."""

from app.enrichment.deterministic import INSUFFICIENT_DETAILS_NOTICE, enrich_item_deterministic
from app.enrichment.taxonomy import compute_weighted_interview_score


def test_weighted_rubric_formula() -> None:
    rubric = {
        "technical_depth": 8.0,        # 2.0
        "industry_relevance": 9.0,     # 1.8
        "interview_applicability": 8.0, # 2.0
        "novelty": 7.0,                # 1.05
        "implementation_relevance": 6.0, # 0.90
    }
    assert compute_weighted_interview_score(rubric) == 7.75


def test_deterministic_fallback_flags_insufficient_source_honestly() -> None:
    thin_item = {
        "title": "Secret Next-Gen AI Chip Announced",
        "item_type": "news",
        "raw_snippet": "Subscribe to continue reading.",
        "raw_content": "",
        "extraction_status": "failed",
        "content_quality_score": 0.12,
    }
    res = enrich_item_deterministic(thin_item, {})
    assert res.enrichment_mode == "Deterministic"
    assert res.enrichment_status == "fallback"
    assert res.score_source == "heuristic"
    assert res.summary_detailed["limitations_or_gap_notice"] == INSUFFICIENT_DETAILS_NOTICE
    assert INSUFFICIENT_DETAILS_NOTICE in res.summary_detailed["technical_details"]
    assert INSUFFICIENT_DETAILS_NOTICE in res.why_interviewers_care
    assert len(res.questions) == 3
    assert {q.level for q in res.questions} == {"understand", "explain", "apply"}


def test_deterministic_fallback_extracts_rich_paper_details() -> None:
    paper_item = {
        "title": "Hybrid Sparse Attention for Long-Context RAG",
        "item_type": "paper",
        "raw_snippet": (
            "Long-context transformers suffer from quadratic attention and KV cache memory bottlenecks. "
            "We introduce hybrid sparse attention with pgvector pre-filtering and FP8 quantization. "
            "Experiments show 48% lower KV cache memory and 2.1x higher throughput at 128k context. "
            "Latency drops from 42ms to 19ms on H100 GPUs under vLLM."
        ),
        "raw_content": (
            "Long-context transformers suffer from quadratic attention and KV cache memory bottlenecks. "
            "We introduce hybrid sparse attention with pgvector pre-filtering and FP8 quantization. "
            "Experiments show 48% lower KV cache memory and 2.1x higher throughput at 128k context. "
            "Latency drops from 42ms to 19ms on H100 GPUs under vLLM."
        ),
        "extraction_status": "full_text",
        "content_quality_score": 0.86,
    }
    res = enrich_item_deterministic(paper_item, {"hf_upvotes": 65, "code_url": "https://github.com/x/y"})
    assert res.summary_detailed["limitations_or_gap_notice"] == ""
    assert "RAG" in res.topics or "Inference & Serving" in res.topics
    assert "KV Cache" in res.key_concepts
    assert res.interview_score >= 6.0
    assert len(res.questions) == 3
