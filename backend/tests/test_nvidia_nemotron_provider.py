"""Tests for NVIDIA NIM Nemotron provider: JSON Schema output, reasoning fields, retry, and backoff."""

import json
import httpx
import pytest
import respx

from app.config import Settings
from app.enrichment.llm_providers import NvidiaNemotronProvider


def _valid_news_json() -> dict:
    return {
        "summary_short": "NVIDIA released Nemotron 3.5 Lightning with MoE efficiency gains for low-latency agents.",
        "summary_detailed": {
            "what_happened": "NVIDIA launched Nemotron 3.5 Lightning (30B total, 3B active parameters).",
            "technical_details": [
                "Mixture-of-Experts routing activates 3B parameters per token.",
                "Supports structured JSON Schema constrained generation and reasoning.",
            ],
            "why_it_matters": "Reduces inference cost and latency for production tool-calling agents.",
            "coverage_differences": "",
            "limitations_or_gap_notice": "",
        },
        "topics": ["Agents", "Inference & Serving", "Architectures"],
        "importance_score": 8.8,
        "rubric": {
            "technical_depth": 8.5,
            "industry_relevance": 9.0,
            "interview_applicability": 8.5,
            "novelty": 8.0,
            "implementation_relevance": 8.0,
        },
        "interview_tracks": ["applied_ml", "system_design"],
        "why_interviewers_care": "Tests understanding of sparse MoE serving trade-offs and active-parameter latency.",
        "key_concepts": ["Mixture of Experts (MoE)", "Structured Outputs", "vLLM"],
        "system_design_angle": "Compare MoE memory footprint (30B weights in VRAM) vs compute per token (3B active).",
        "questions": [
            {
                "track": "research",
                "level": "understand",
                "difficulty": "Core",
                "question_type": "fundamental",
                "question": "Why does a 30B-A3B MoE model run faster than a dense 30B model?",
                "answer_framework": ["Only 3B active parameters participate in per-token FFN FLOPs."],
                "follow_up": "What happens to VRAM capacity requirements?",
            },
            {
                "track": "system_design",
                "level": "explain",
                "difficulty": "Deep Dive",
                "question_type": "technical",
                "question": "What serving bottlenecks appear in MoE inference under small batch sizes?",
                "answer_framework": ["Memory bandwidth dominates when loading all active expert weights."],
                "follow_up": "How does expert parallelism mitigate this?",
            },
            {
                "track": "applied_ml",
                "level": "apply",
                "difficulty": "Staff/Design",
                "question_type": "system_design",
                "question": "Design a multi-tenant agent router using structured outputs and MoE serving.",
                "answer_framework": ["Use grammar-constrained decoding and paged KV caching."],
                "follow_up": "How do you prevent token-level latency spikes?",
            },
        ],
    }


@respx.mock
async def test_nvidia_nim_uses_json_schema_and_handles_reasoning_field(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key")
    from app.config import get_settings

    get_settings.cache_clear()
    cfg = get_settings()

    route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "reasoning_content": "Internal chain of thought separate from content.",
                            "content": json.dumps(_valid_news_json()),
                        }
                    }
                ]
            },
        )
    )

    item = {
        "item_type": "news",
        "title": "Nemotron 3.5 Lightning",
        "source_name": "NVIDIA AI Blog",
        "url": "https://blogs.nvidia.com/nemotron",
        "extraction_status": "full_text",
        "content_quality_score": 0.9,
        "raw_content": "NVIDIA released Nemotron 3.5 Lightning MoE model with 3B active parameters.",
    }

    async with httpx.AsyncClient() as client:
        provider = NvidiaNemotronProvider(cfg, client, backoff_base_seconds=0.01)
        result = await provider.enrich(item, {})

    assert route.called
    sent_payload = json.loads(route.calls[0].request.content)
    assert sent_payload["response_format"]["type"] == "json_schema"
    assert sent_payload["response_format"]["json_schema"]["strict"] is True
    assert sent_payload["response_format"]["json_schema"]["schema"]["additionalProperties"] is False

    assert result.enrichment_mode == "NVIDIA Nemotron"
    assert result.score_source == "llm"
    assert result.interview_score == 8.45
    assert provider.telemetry.requests_succeeded == 1


@respx.mock
async def test_nvidia_nim_falls_back_to_json_object_and_retries_rate_limit(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key")
    from app.config import get_settings

    get_settings.cache_clear()
    cfg = get_settings()

    route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").mock(
        side_effect=[
            httpx.Response(429, json={"error": "rate_limited"}),
            httpx.Response(400, json={"error": "json_schema not supported for this model"}),
            httpx.Response(
                200,
                json={"choices": [{"message": {"content": json.dumps(_valid_news_json())}}]},
            ),
        ]
    )

    item = {
        "item_type": "news",
        "title": "Nemotron Test",
        "source_name": "NVIDIA",
        "url": "https://blogs.nvidia.com/x",
        "raw_content": "Test content for NIM backoff and schema downgrade.",
    }

    async with httpx.AsyncClient() as client:
        provider = NvidiaNemotronProvider(cfg, client, backoff_base_seconds=0.001)
        result = await provider.enrich(item, {})

    assert route.call_count == 3
    last_payload = json.loads(route.calls[-1].request.content)
    assert last_payload["response_format"] == {"type": "json_object"}
    assert provider.telemetry.rate_limit_errors == 1
    assert provider.telemetry.requests_succeeded == 1
    assert result.enrichment_status == "enriched"


@respx.mock
async def test_nvidia_nim_retries_once_on_invalid_json_then_raises(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key")
    monkeypatch.setenv("LLM_RETRY_LIMIT", "1")
    from app.config import get_settings

    get_settings.cache_clear()
    cfg = get_settings()

    route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").mock(
        side_effect=[
            httpx.Response(200, json={"choices": [{"message": {"content": "{not valid json"}}]}),
            httpx.Response(200, json={"choices": [{"message": {"content": "{still broken"}}]}),
        ]
    )

    item = {
        "item_type": "news",
        "title": "Broken JSON Test",
        "source_name": "NVIDIA",
        "url": "https://blogs.nvidia.com/bad",
        "raw_content": "Test content.",
    }

    async with httpx.AsyncClient() as client:
        provider = NvidiaNemotronProvider(cfg, client, backoff_base_seconds=0.001)
        with pytest.raises(json.JSONDecodeError):
            await provider.enrich(item, {})

    assert route.call_count == 2
    assert provider.telemetry.invalid_json_errors == 2
    assert provider.telemetry.requests_failed == 2
