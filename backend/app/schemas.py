"""Pydantic domain and API schemas for ainews."""

from typing import Any, Literal
from pydantic import BaseModel, Field

ItemType = Literal["news", "paper", "repo"]
ExtractionStatus = Literal["pending", "full_text", "snippet_only", "failed"]
EnrichmentStatus = Literal["pending", "enriched", "cached", "fallback", "failed"]
SourceRelationship = Literal["primary", "related_coverage", "discussion", "code_repo"]


class RawFetchedItem(BaseModel):
    """Normalized record emitted by an individual source fetcher."""

    source_slug: str
    source_name: str
    source_category: str
    item_type: ItemType
    title: str
    url: str
    canonical_url: str = ""
    authors: str = ""
    published_at: str
    raw_snippet: str = ""
    raw_content: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    arxiv_id: str | None = None
    priority_hint: int = 0


class ItemSourceOut(BaseModel):
    """Coverage/discussion/code link associated with a consolidated item."""

    id: int | None = None
    source_slug: str
    source_name: str
    url: str
    title: str = ""
    relationship: SourceRelationship = "primary"
    discovered_at: str


class SourceOut(BaseModel):
    """Configured feed/API source."""

    id: int
    slug: str
    name: str
    source_type: str
    url: str
    category: str
    enabled: bool
    last_fetched_at: str | None = None
    last_success_at: str | None = None
    consecutive_failures: int = 0
    last_error: str | None = None


class SourceUpdateIn(BaseModel):
    enabled: bool


class ItemOut(BaseModel):
    """Consolidated news, research paper, or repository item."""

    id: int
    external_id: str
    canonical_url: str
    content_hash: str
    duplicate_group_id: str
    item_type: ItemType
    title: str
    url: str
    source_slug: str
    source_name: str
    authors: str = ""
    published_at: str
    fetched_at: str
    digest_date: str
    raw_snippet: str = ""
    raw_content: str = ""
    extraction_status: ExtractionStatus = "pending"
    enrichment_status: EnrichmentStatus = "pending"
    content_quality_score: float = 0.0
    summary_short: str = ""
    summary_detailed: dict[str, Any] = Field(default_factory=dict)
    topics: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    importance_score: float = 5.0
    interview_score: float = 0.0
    score_source: str = "heuristic"
    rubric: dict[str, float] = Field(default_factory=dict)
    interview_tracks: list[str] = Field(default_factory=list)
    enrichment_mode: str = "pending"
    last_enriched_at: str | None = None
    is_bookmarked: bool = False
    is_read: bool = False
    why_interviewers_care: str = ""
    key_concepts: list[str] = Field(default_factory=list)
    system_design_angle: str = ""
    related_sources: list[ItemSourceOut] = Field(default_factory=list)


class ItemPatchIn(BaseModel):
    is_bookmarked: bool | None = None
    is_read: bool | None = None


class DigestCounts(BaseModel):
    total: int = 0
    news: int = 0
    papers: int = 0
    repos: int = 0
    interview: int = 0
    bookmarked: int = 0


class DigestResponse(BaseModel):
    digest_date: str
    counts: DigestCounts
    items: list[ItemOut]


class DigestRunOut(BaseModel):
    id: int
    digest_date: str
    trigger_type: str
    started_at: str
    finished_at: str | None = None
    status: str
    lock_owner: str | None = None
    items_fetched: int = 0
    items_clustered: int = 0
    items_enriched: int = 0
    errors: list[str] = Field(default_factory=list)


class RefreshTriggerResponse(BaseModel):
    accepted: bool
    already_running: bool = False
    run_id: int
    message: str


class EnrichmentRunOut(BaseModel):
    id: int
    digest_run_id: int
    provider: str
    model: str
    started_at: str
    finished_at: str | None = None
    requests_total: int = 0
    requests_succeeded: int = 0
    requests_failed: int = 0
    rate_limit_errors: int = 0
    invalid_json_errors: int = 0
    fallback_count: int = 0
    cache_hits: int = 0
    avg_latency_ms: float = 0.0


class ProviderHealthOut(BaseModel):
    total_runs: int = 0
    requests_total: int = 0
    requests_succeeded: int = 0
    requests_failed: int = 0
    success_rate: float = 1.0
    rate_limit_errors: int = 0
    invalid_json_errors: int = 0
    fallback_count: int = 0
    cache_hits: int = 0
    avg_latency_ms: float = 0.0
    latest_enrichment_run: EnrichmentRunOut | None = None


class HealthResponse(BaseModel):
    status: str
    db_path: str
    timezone: str
    active_provider: str
    active_model: str
    latest_run: DigestRunOut | None = None
    enrichment_health: ProviderHealthOut | None = None
