"""Tests for URL canonicalization, content hashing, and article quality scoring."""

from app.ingestion.normalizer import (
    canonicalize_url,
    clean_extracted_prose,
    compute_content_hash,
    extract_arxiv_id,
    normalize_title_tokens,
)
from app.ingestion.quality import assess_content_quality


def test_canonicalize_url_strips_tracking_and_normalizes_arxiv() -> None:
    assert (
        canonicalize_url("http://www.Example.com/blog/ai-post/?utm_source=hn&ref=top&id=42#section")
        == "https://example.com/blog/ai-post?id=42"
    )
    assert canonicalize_url("https://arxiv.org/pdf/2503.01234v2.pdf") == "https://arxiv.org/abs/2503.01234"
    assert extract_arxiv_id("https://huggingface.co/papers/2503.01234") == "2503.01234"


def test_content_hash_stability() -> None:
    h1 = compute_content_hash("Nemotron 3.5 Release", "New   MoE model   with low latency.")
    h2 = compute_content_hash("nemotron 3.5 release", "New MoE model with low latency.")
    h3 = compute_content_hash("Nemotron 3.5 Release", "Updated benchmark numbers added.")
    assert h1 == h2
    assert h1 != h3


def test_normalize_title_tokens() -> None:
    tokens = normalize_title_tokens("Introducing the New Nemotron-3.5 Model for Agents!")
    assert "nemotron" in tokens
    assert "agents" in tokens
    assert "the" not in tokens


def test_quality_assessment_distinguishes_technical_article_from_paywall() -> None:
    rich_text = (
        "NVIDIA published detailed benchmark results for its Nemotron transformer architecture. "
        "The model reduces KV cache memory footprint by 40% during long-context inference using grouped-query attention. "
        "Training used FP8 quantization and synthetic reasoning datasets across 16,000 GPUs. "
        "Latency dropped from 45ms to 18ms per token under vLLM serving at 100 concurrent requests. "
        "Evaluation on SWE-bench and reasoning benchmarks shows strong gains for agentic tool use."
    )
    score_rich, status_rich = assess_content_quality("Nemotron Architecture", rich_text, "", "news")
    assert status_rich == "full_text"
    assert score_rich >= 0.7

    score_paywall, status_paywall = assess_content_quality(
        "Exclusive AI Story",
        "Please enable cookies and subscribe to continue reading this article.",
        "",
        "news",
    )
    assert status_paywall == "failed"
    assert score_paywall < 0.2


def test_clean_extracted_prose_strips_tables_cli_code_and_midword_truncation() -> None:
    messy = """Introducing Inkling 2 Mini
Last updated November 16, 2026
Inkling 2 Mini is a looped transformer model with 26B total and 3B active parameters.
| Config | Decode (tok/s) | Prefill |
|---|---|---|
| vLLM | 157.0 | 20.7K |
hf endpoints deploy inkling2mini \\
  --namespace <your-org> \\
  --repo thinkingmachines/Inkling-2-Mini \\
  --speculative-config '{"method":"dspark"}'
import torch
from transformers import AutoModelForMultimodalLM
It improves coding and agentic tool use latency by 2.4x on a single GPU.
This sentence gets cut off at the end because of max chars and ends adapting the vi"""

    cleaned = clean_extracted_prose(messy, title="Introducing Inkling 2 Mini", max_chars=240)
    assert "|" not in cleaned
    assert "\\" not in cleaned
    assert "hf endpoints" not in cleaned
    assert "import torch" not in cleaned
    assert "Last updated" not in cleaned
    assert not cleaned.startswith("Introducing Inkling 2 Mini")
    assert "adapting the vi" not in cleaned
    assert cleaned.endswith(".")
