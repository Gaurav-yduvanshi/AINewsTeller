"""AI topic taxonomy, 4-track interview classification, and 5-dimension rubric scoring."""

import re

TRACK_LABELS = {
    "applied_ml": "Applied ML & GenAI",
    "system_design": "ML System Design & MLOps",
    "research": "AI Research & Foundations",
    "industry": "Product, Strategy & Industry",
}

TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Agents": ("agent", "agentic", "tool use", "tool calling", "mcp", "workflow", "orchestration", "autonomous"),
    "RAG": ("rag", "retrieval", "vector", "embedding", "hybrid search", "bm25", "rerank", "pgvector", "chunking"),
    "Fine-Tuning & RL": ("fine-tuning", "finetuning", "lora", "qlora", "rlhf", "dpo", "grpo", "rlvr", "post-training", "sft"),
    "Inference & Serving": ("inference", "vllm", "sglang", "kv cache", "kv-cache", "speculative decoding", "quantization", "fp8", "int4", "throughput", "latency", "serving"),
    "Reasoning": ("reasoning", "chain-of-thought", "test-time compute", "verifier", "math", "planning", "reflection"),
    "Architectures": ("transformer", "attention", "moe", "mixture of experts", "state space", "mamba", "sparse", "context window"),
    "Evals & Safety": ("eval", "evaluation", "benchmark", "alignment", "safety", "guardrail", "red team", "hallucination"),
    "Multimodal": ("multimodal", "vision", "audio", "video", "speech", "image generation", "diffusion", "vlm"),
    "Open Source": ("open-weight", "open source", "apache 2.0", "mit license", "hugging face", "weights", "github"),
    "Industry & Policy": ("funding", "acquisition", "pricing", "enterprise", "regulation", "policy", "api", "release", "launch"),
}

TRACK_KEYWORDS: dict[str, tuple[str, ...]] = {
    "applied_ml": (
        "rag", "retrieval", "agent", "mcp", "tool", "prompt", "eval", "fine-tuning", "lora",
        "dpo", "grpo", "structured output", "embedding", "rerank", "context", "workflow",
    ),
    "system_design": (
        "latency", "throughput", "vllm", "sglang", "kv cache", "kv-cache", "speculative",
        "quantization", "fp8", "cluster", "gpu", "cuda", "distributed", "batching",
        "cache", "routing", "scaling", "pgvector", "postgres", "rate limit", "sla",
    ),
    "research": (
        "arxiv", "paper", "theorem", "attention", "transformer", "moe", "ablation",
        "scaling law", "rlvr", "post-training", "benchmark", "baseline", "loss", "gradient",
        "architecture", "state space", "reasoning",
    ),
    "industry": (
        "openai", "anthropic", "deepmind", "google", "meta", "nvidia", "pricing",
        "open-weight", "enterprise", "policy", "regulation", "funding", "release", "launch",
    ),
}

CONCEPT_CATALOG: list[tuple[str, str]] = [
    ("kv cache", "KV Cache"),
    ("kv-cache", "KV Cache"),
    ("speculative decoding", "Speculative Decoding"),
    ("vllm", "vLLM"),
    ("sglang", "SGLang"),
    ("rag", "RAG"),
    ("hybrid search", "Hybrid Search"),
    ("rerank", "Cross-Encoder Reranking"),
    ("pgvector", "pgvector"),
    ("mcp", "Model Context Protocol (MCP)"),
    ("tool calling", "Tool Calling"),
    ("grpo", "GRPO"),
    ("dpo", "DPO"),
    ("rlhf", "RLHF"),
    ("lora", "LoRA"),
    ("fp8", "FP8 Quantization"),
    ("quantization", "Quantization"),
    ("moe", "Mixture of Experts (MoE)"),
    ("mixture of experts", "Mixture of Experts (MoE)"),
    ("grouped-query attention", "Grouped-Query Attention (GQA)"),
    ("sparse attention", "Sparse Attention"),
    ("test-time compute", "Test-Time Compute"),
    ("structured output", "Structured Outputs"),
    ("eval", "LLM Evaluations"),
    ("benchmark", "Benchmarking"),
    ("cuda", "CUDA Kernels"),
]

NUMERIC_METRIC_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:%|x|ms|s|gb|tb|b|m|k)\b", re.IGNORECASE)


def classify_topics(title: str, text: str) -> list[str]:
    """Classify item into matching AI topic tags deterministically."""
    haystack = f"{title} {text}".lower()
    matched: list[str] = []
    for topic, keywords in TOPIC_KEYWORDS.items():
        if any(kw in haystack for kw in keywords):
            matched.append(topic)
    if not matched:
        matched.append("AI Developments")
    return matched[:5]


def classify_interview_tracks(title: str, text: str, item_type: str) -> list[str]:
    """Identify relevant interview preparation tracks among the 4 core tracks."""
    haystack = f"{title} {text}".lower()
    scores: list[tuple[int, str]] = []
    for track, keywords in TRACK_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in haystack)
        if track == "research" and item_type == "paper":
            hits += 2
        if track == "applied_ml" and item_type == "repo":
            hits += 1
        if hits > 0:
            scores.append((hits, track))
    scores.sort(key=lambda pair: pair[0], reverse=True)
    tracks = [track for _, track in scores[:3]]
    if not tracks:
        tracks = ["research"] if item_type == "paper" else ["industry"]
    return tracks


def extract_key_concepts(title: str, text: str, max_concepts: int = 6) -> list[str]:
    """Extract canonical technical concepts present in the text."""
    haystack = f"{title} {text}".lower()
    concepts: list[str] = []
    for pattern, label in CONCEPT_CATALOG:
        if pattern in haystack and label not in concepts:
            concepts.append(label)
        if len(concepts) >= max_concepts:
            break
    return concepts


def compute_weighted_interview_score(rubric: dict[str, float]) -> float:
    """Compute exact 5-dimension weighted interview score in [0.0, 10.0]."""
    score = (
        float(rubric.get("technical_depth", 0.0)) * 0.25
        + float(rubric.get("industry_relevance", 0.0)) * 0.20
        + float(rubric.get("interview_applicability", 0.0)) * 0.25
        + float(rubric.get("novelty", 0.0)) * 0.15
        + float(rubric.get("implementation_relevance", 0.0)) * 0.15
    )
    return round(min(max(score, 0.0), 10.0), 2)


def compute_heuristic_rubric(
    title: str,
    text: str,
    item_type: str,
    quality_score: float,
    metadata: dict,
) -> tuple[dict[str, float], float]:
    """Estimate the 5-dimension interview rubric strictly from observable signals."""
    haystack = f"{title} {text}".lower()
    concepts = extract_key_concepts(title, text, max_concepts=10)
    metric_hits = len(NUMERIC_METRIC_RE.findall(text))

    tech_depth = min(
        10.0,
        2.5
        + len(concepts) * 0.85
        + min(metric_hits, 4) * 0.45
        + (1.5 if item_type == "paper" else 0.0)
        + quality_score * 1.5,
    )
    industry_rel = min(
        10.0,
        3.0
        + (1.5 if any(k in haystack for k in ("openai", "anthropic", "nvidia", "google", "meta", "enterprise", "production")) else 0.0)
        + (1.5 if int(metadata.get("hn_points", 0) or 0) >= 80 else 0.0)
        + (1.5 if int(metadata.get("hf_upvotes", 0) or 0) >= 30 else 0.0)
        + (1.2 if int(metadata.get("github_stars", 0) or 0) >= 500 else 0.0),
    )
    interview_app = min(
        10.0,
        2.5
        + len(concepts) * 0.9
        + (1.5 if any(k in haystack for k in ("latency", "rag", "agent", "kv", "eval", "scaling", "quantization", "fine-tuning")) else 0.0)
        + quality_score * 1.2,
    )
    novelty = min(
        10.0,
        3.0
        + (2.0 if any(k in haystack for k in ("propose", "novel", "new", "first", "outperform", "state-of-the-art", "sota")) else 0.0)
        + (1.5 if item_type == "paper" else 0.5)
        + min(metric_hits, 3) * 0.5,
    )
    impl_rel = min(
        10.0,
        2.5
        + (2.0 if metadata.get("code_url") or item_type == "repo" else 0.0)
        + (2.0 if any(k in haystack for k in ("vllm", "sglang", "pgvector", "api", "github", "python", "pytorch", "cuda", "fp8", "deploy")) else 0.0)
        + len(concepts) * 0.5,
    )

    if quality_score < 0.35:
        tech_depth = min(tech_depth, 4.5)
        interview_app = min(interview_app, 4.8)

    rubric = {
        "technical_depth": round(tech_depth, 2),
        "industry_relevance": round(industry_rel, 2),
        "interview_applicability": round(interview_app, 2),
        "novelty": round(novelty, 2),
        "implementation_relevance": round(impl_rel, 2),
    }
    return rubric, compute_weighted_interview_score(rubric)
