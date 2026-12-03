"""LLM provider adapters prioritizing NVIDIA NIM Nemotron with JSON Schema constrained output."""

import asyncio
from dataclasses import dataclass
import json
import logging
import random
import re
import time
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.enrichment.schemas import (
    NewsEnrichmentLLMOut,
    PaperEnrichmentLLMOut,
    RepoEnrichmentLLMOut,
    UnifiedEnrichmentResult,
)
from app.enrichment.taxonomy import compute_weighted_interview_score

logger = logging.getLogger(__name__)

THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)

PROVIDER_DISPLAY_NAMES = {
    "nvidia": "NVIDIA Nemotron",
    "gemini": "Gemini",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "deterministic": "Deterministic",
}


@dataclass
class ProviderTelemetry:
    requests_total: int = 0
    requests_succeeded: int = 0
    requests_failed: int = 0
    rate_limit_errors: int = 0
    invalid_json_errors: int = 0
    total_latency_ms: float = 0.0

    @property
    def avg_latency_ms(self) -> float:
        if self.requests_total == 0:
            return 0.0
        return round(self.total_latency_ms / self.requests_total, 2)


def _enforce_strict_json_schema(node: Any) -> Any:
    """Recursively add additionalProperties=false for strict JSON Schema mode."""
    if isinstance(node, dict):
        updated = {k: _enforce_strict_json_schema(v) for k, v in node.items()}
        if updated.get("type") == "object" and "additionalProperties" not in updated:
            updated["additionalProperties"] = False
        return updated
    if isinstance(node, list):
        return [_enforce_strict_json_schema(item) for item in node]
    return node


def _schema_model_for_item(item_type: str) -> type[BaseModel]:
    if item_type == "paper":
        return PaperEnrichmentLLMOut
    if item_type == "repo":
        return RepoEnrichmentLLMOut
    return NewsEnrichmentLLMOut


def _extract_json_text(raw_content: str) -> str:
    """Clean optional inline reasoning tags or markdown fences from model text."""
    text = (raw_content or "").strip()
    if "<think>" in text.lower():
        text = THINK_BLOCK_RE.sub("", text).strip()
    if text.startswith("```"):
        text = CODE_FENCE_RE.sub("", text).strip()
    return text


def _build_prompts(item: dict[str, Any], metadata: dict[str, Any], max_chars: int) -> tuple[str, str]:
    item_type = str(item.get("item_type") or "news")
    title = str(item.get("title") or "")
    source_name = str(item.get("source_name") or "")
    raw_content = str(item.get("raw_content") or item.get("raw_snippet") or "")[:max_chars]
    related = metadata.get("related_headlines") or []
    related_block = f"\nRelated coverage headlines: {'; '.join(related[:5])}" if related else ""

    system_prompt = (
        "You are an expert AI research analyst and staff ML interview coach. "
        "Analyze the provided AI news, research paper, or repository and return ONLY valid JSON matching the requested schema. "
        "CRITICAL GROUNDING RULE: Ground every technical claim strictly in the provided text. "
        "Do NOT invent benchmarks, datasets, equations, or implementation claims absent from the source. "
        "If technical details are sparse, state so honestly in limitations_or_gap_notice.\n"
        "For interview preparation, generate 3 to 5 questions spanning:\n"
        "- level='understand' (Core fundamentals: what problem is solved & key concepts)\n"
        "- level='explain' (Deep Dive: architecture, intuition, and comparison vs alternatives)\n"
        "- level='apply' (Staff/Design: production system design, scalability, latency/cost trade-offs, failure modes)\n"
        "Score the 5 rubric dimensions (0-10): technical_depth, industry_relevance, interview_applicability, novelty, implementation_relevance."
    )

    user_prompt = (
        f"Item Type: {item_type}\n"
        f"Title: {title}\n"
        f"Primary Source: {source_name}\n"
        f"URL: {item.get('url', '')}{related_block}\n"
        f"Extraction Status: {item.get('extraction_status', 'unknown')} "
        f"(Quality Score: {item.get('content_quality_score', 0.0)})\n\n"
        f"Source Content:\n{raw_content}"
    )
    return system_prompt, user_prompt


class BaseLLMProvider:
    """Base adapter for structured enrichment providers."""

    provider_name: str = "base"

    def __init__(
        self,
        model: str,
        settings: Settings,
        client: httpx.AsyncClient,
        *,
        backoff_base_seconds: float = 1.0,
    ):
        self.model = model
        self.settings = settings
        self.client = client
        self.backoff_base_seconds = backoff_base_seconds
        self.telemetry = ProviderTelemetry()

    @property
    def display_mode(self) -> str:
        return PROVIDER_DISPLAY_NAMES.get(self.provider_name, self.provider_name)

    async def enrich(self, item: dict[str, Any], metadata: dict[str, Any]) -> UnifiedEnrichmentResult:
        """Enrich one item with retry-once on invalid JSON/validation and backoff on 429/503."""
        item_type = str(item.get("item_type") or "news")
        schema_cls = _schema_model_for_item(item_type)
        system_prompt, user_prompt = _build_prompts(item, metadata, self.settings.max_content_chars)

        use_json_schema = True
        max_json_attempts = 1 + self.settings.llm_retry_limit
        last_error: Exception | None = None

        for json_attempt in range(max_json_attempts):
            start = time.perf_counter()
            self.telemetry.requests_total += 1
            try:
                raw_text = await self._call_with_rate_limit_backoff(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    schema_cls=schema_cls,
                    use_json_schema=use_json_schema,
                )
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                self.telemetry.total_latency_ms += elapsed_ms

                cleaned = _extract_json_text(raw_text)
                parsed_dict = json.loads(cleaned)
                validated = schema_cls.model_validate(parsed_dict)
                self.telemetry.requests_succeeded += 1
                return self._to_unified_result(validated)

            except SchemaUnsupportedError:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                self.telemetry.total_latency_ms += elapsed_ms
                use_json_schema = False
                # Retry immediately with json_object mode without counting as invalid JSON
                try:
                    start_fallback = time.perf_counter()
                    self.telemetry.requests_total += 1
                    raw_text = await self._call_with_rate_limit_backoff(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        schema_cls=schema_cls,
                        use_json_schema=False,
                    )
                    self.telemetry.total_latency_ms += (time.perf_counter() - start_fallback) * 1000.0
                    cleaned = _extract_json_text(raw_text)
                    validated = schema_cls.model_validate(json.loads(cleaned))
                    self.telemetry.requests_succeeded += 1
                    return self._to_unified_result(validated)
                except (json.JSONDecodeError, ValidationError) as exc:
                    self.telemetry.invalid_json_errors += 1
                    self.telemetry.requests_failed += 1
                    last_error = exc
                except Exception as exc:
                    self.telemetry.requests_failed += 1
                    last_error = exc

            except (json.JSONDecodeError, ValidationError) as exc:
                self.telemetry.total_latency_ms += (time.perf_counter() - start) * 1000.0
                self.telemetry.invalid_json_errors += 1
                self.telemetry.requests_failed += 1
                last_error = exc
                logger.warning(
                    "%s returned invalid JSON/schema on attempt %d/%d: %s",
                    self.provider_name,
                    json_attempt + 1,
                    max_json_attempts,
                    exc,
                )
            except Exception as exc:
                self.telemetry.total_latency_ms += (time.perf_counter() - start) * 1000.0
                self.telemetry.requests_failed += 1
                last_error = exc
                break

        assert last_error is not None
        raise last_error

    async def _call_with_rate_limit_backoff(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_cls: type[BaseModel],
        use_json_schema: bool,
    ) -> str:
        max_rate_retries = 2
        for attempt in range(max_rate_retries + 1):
            try:
                return await self._invoke_api(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    schema_cls=schema_cls,
                    use_json_schema=use_json_schema,
                )
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status in (429, 503):
                    self.telemetry.rate_limit_errors += 1
                    if attempt < max_rate_retries:
                        jitter = random.uniform(0.0, 0.25 * self.backoff_base_seconds)
                        delay = (self.backoff_base_seconds * (2**attempt)) + jitter
                        await asyncio.sleep(delay)
                        continue
                raise

    async def _invoke_api(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_cls: type[BaseModel],
        use_json_schema: bool,
    ) -> str:
        raise NotImplementedError

    def _to_unified_result(self, validated: BaseModel) -> UnifiedEnrichmentResult:
        data = validated.model_dump()
        rubric = {k: float(v) for k, v in data["rubric"].items()}
        interview_score = compute_weighted_interview_score(rubric)
        return UnifiedEnrichmentResult(
            summary_short=data["summary_short"],
            summary_detailed=data["summary_detailed"],
            topics=data["topics"],
            importance_score=round(float(data["importance_score"]), 2),
            interview_score=interview_score,
            score_source="llm",
            rubric=rubric,
            interview_tracks=data["interview_tracks"],
            why_interviewers_care=data["why_interviewers_care"],
            key_concepts=data["key_concepts"],
            system_design_angle=data.get("system_design_angle", ""),
            questions=validated.questions,  # type: ignore[attr-defined]
            enrichment_mode=self.display_mode,
            enrichment_status="enriched",
        )


class SchemaUnsupportedError(Exception):
    """Raised when an OpenAI-compatible endpoint rejects json_schema constraint."""


class OpenAICompatibleProvider(BaseLLMProvider):
    """Shared OpenAI-compatible chat completions adapter (NVIDIA NIM & OpenAI)."""

    def __init__(
        self,
        *,
        provider_name: str,
        api_key: str,
        base_url: str,
        model: str,
        settings: Settings,
        client: httpx.AsyncClient,
        backoff_base_seconds: float = 1.0,
    ):
        super().__init__(model, settings, client, backoff_base_seconds=backoff_base_seconds)
        self.provider_name = provider_name
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    async def _invoke_api(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_cls: type[BaseModel],
        use_json_schema: bool,
    ) -> str:
        schema_dict = _enforce_strict_json_schema(schema_cls.model_json_schema())
        if use_json_schema:
            response_format: dict[str, Any] = {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_cls.__name__,
                    "strict": True,
                    "schema": schema_dict,
                },
            }
            sys_msg = system_prompt
        else:
            response_format = {"type": "json_object"}
            sys_msg = f"{system_prompt}\n\nJSON Schema:\n{json.dumps(schema_dict)}"

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 2048,
            "response_format": response_format,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        resp = await self.client.post(
            f"{self.base_url}/chat/completions",
            json=payload,
            headers=headers,
            timeout=self.settings.llm_timeout_seconds,
        )
        if resp.status_code in (400, 422) and use_json_schema:
            body_lower = resp.text.lower()
            if "json_schema" in body_lower or "response_format" in body_lower or "schema" in body_lower:
                raise SchemaUnsupportedError(resp.text)
        resp.raise_for_status()

        data = resp.json()
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            # Some OpenAI-compatible responses return list of text parts
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        return str(content or "")


class NvidiaNemotronProvider(OpenAICompatibleProvider):
    """NVIDIA NIM Cloud API adapter for Nemotron models."""

    def __init__(
        self,
        settings: Settings,
        client: httpx.AsyncClient,
        *,
        backoff_base_seconds: float = 1.0,
    ):
        super().__init__(
            provider_name="nvidia",
            api_key=settings.nvidia_api_key,
            base_url=settings.nvidia_base_url,
            model=settings.nvidia_model,
            settings=settings,
            client=client,
            backoff_base_seconds=backoff_base_seconds,
        )


class GeminiProvider(BaseLLMProvider):
    """Google Gemini REST API adapter using responseSchema."""

    provider_name = "gemini"

    async def _invoke_api(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_cls: type[BaseModel],
        use_json_schema: bool,
    ) -> str:
        schema_dict = schema_cls.model_json_schema()
        gen_cfg: dict[str, Any] = {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        }
        if use_json_schema:
            gen_cfg["responseJsonSchema"] = schema_dict

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": gen_cfg,
        }
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.settings.gemini_api_key}"
        )
        resp = await self.client.post(url, json=payload, timeout=self.settings.llm_timeout_seconds)
        if resp.status_code in (400, 422) and use_json_schema:
            raise SchemaUnsupportedError(resp.text)
        resp.raise_for_status()
        data = resp.json()
        parts = (((data.get("candidates") or [{}])[0]).get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts if isinstance(p, dict))


class AnthropicProvider(BaseLLMProvider):
    """Anthropic Messages API adapter using structured JSON tool/prompt output."""

    provider_name = "anthropic"

    async def _invoke_api(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_cls: type[BaseModel],
        use_json_schema: bool,
    ) -> str:
        schema_dict = schema_cls.model_json_schema()
        payload = {
            "model": self.model,
            "max_tokens": 2048,
            "system": f"{system_prompt}\n\nReturn ONLY JSON matching schema:\n{json.dumps(schema_dict)}",
            "messages": [{"role": "user", "content": user_prompt}],
        }
        headers = {
            "x-api-key": self.settings.anthropic_api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        resp = await self.client.post(
            "https://api.anthropic.com/v1/messages",
            json=payload,
            headers=headers,
            timeout=self.settings.llm_timeout_seconds,
        )
        resp.raise_for_status()
        data = resp.json()
        blocks = data.get("content") or []
        return "".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text")


def create_llm_provider(
    settings: Settings,
    client: httpx.AsyncClient,
    *,
    backoff_base_seconds: float = 1.0,
) -> BaseLLMProvider | None:
    """Instantiate configured LLM provider or return None for deterministic mode."""
    provider, model = settings.resolve_active_provider()
    if provider == "nvidia":
        return NvidiaNemotronProvider(settings, client, backoff_base_seconds=backoff_base_seconds)
    if provider == "openai":
        return OpenAICompatibleProvider(
            provider_name="openai",
            api_key=settings.openai_api_key,
            base_url="https://api.openai.com/v1",
            model=model,
            settings=settings,
            client=client,
            backoff_base_seconds=backoff_base_seconds,
        )
    if provider == "gemini":
        return GeminiProvider(model, settings, client, backoff_base_seconds=backoff_base_seconds)
    if provider == "anthropic":
        return AnthropicProvider(model, settings, client, backoff_base_seconds=backoff_base_seconds)
    return None
