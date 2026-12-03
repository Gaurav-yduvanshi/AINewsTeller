"""Article & abstract quality assessment utilities."""

import re

BOILERPLATE_MARKERS = (
    "enable javascript",
    "please enable cookies",
    "subscribe to continue reading",
    "already a subscriber",
    "access denied",
    "403 forbidden",
    "cloudflare",
    "verify you are human",
    "sign in to read",
)

TECHNICAL_SIGNAL_TERMS = {
    "model", "transformer", "attention", "benchmark", "latency", "throughput",
    "inference", "training", "fine-tuning", "rag", "retrieval", "agent",
    "token", "context", "parameter", "quantization", "kv cache", "gpu",
    "architecture", "dataset", "evaluation", "reasoning", "rlhf", "dpo", "grpo",
    "diffusion", "multimodal", "open-weight", "weights", "api", "paper", "arxiv",
}

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def assess_content_quality(
    title: str,
    raw_content: str,
    raw_snippet: str,
    item_type: str = "news",
) -> tuple[float, str]:
    """Return (content_quality_score in [0.0, 1.0], extraction_status).

    extraction_status is one of: 'full_text', 'snippet_only', 'failed'.
    """
    content = (raw_content or "").strip()
    snippet = (raw_snippet or "").strip()
    best_text = content if len(content) >= len(snippet) else snippet

    if not best_text:
        return (0.05, "failed")

    lowered = best_text.lower()
    if any(marker in lowered for marker in BOILERPLATE_MARKERS) and len(best_text) < 800:
        return (0.12, "failed")

    if item_type == "paper":
        extraction_status = "full_text" if len(best_text) >= 250 else "snippet_only"
    elif item_type == "repo":
        extraction_status = "full_text" if len(best_text) >= 120 else "snippet_only"
    else:
        extraction_status = "full_text" if len(content) >= 350 else "snippet_only"

    length_cap = 800.0 if item_type == "paper" else 1000.0
    length_score = min(len(best_text) / length_cap, 1.0) * 0.45
    sentences = [s for s in SENTENCE_SPLIT_RE.split(best_text) if len(s.strip()) > 20]
    sentence_score = min(len(sentences) / 5.0, 1.0) * 0.25

    combined_lower = f"{title} {best_text}".lower()
    term_hits = sum(1 for term in TECHNICAL_SIGNAL_TERMS if term in combined_lower)
    tech_score = min(term_hits / 5.0, 1.0) * 0.30

    quality = round(min(max(length_score + sentence_score + tech_score, 0.05), 1.0), 3)
    return (quality, extraction_status)
