"""Cross-source deduplication and story clustering."""

from dataclasses import dataclass, field
import hashlib
import re
from typing import Any

from app.ingestion.normalizer import (
    canonicalize_url,
    compute_content_hash,
    compute_external_id,
    normalize_title_tokens,
)
from app.ingestion.quality import assess_content_quality
from app.schemas import RawFetchedItem

CATEGORY_PRIORITY = {
    "research": 40,
    "lab_blog": 35,
    "news": 20,
    "community": 15,
    "code": 10,
}

# Distinctive entity/topic tokens for cross-headline matching when titles differ.
ENTITY_RE = re.compile(
    r"\b(?:openai|anthropic|claude|gpt-?\d[\w.-]*|gemini|llama-?\d[\w.-]*|nemotron[\w.-]*|"
    r"deepseek[\w.-]*|qwen[\w.-]*|mistral|meta|deepmind|nvidia|huggingface|pytorch|"
    r"vllm|sglang|sora|o[134]-?mini|o[134]|grok[\w.-]*)\b",
    re.IGNORECASE,
)

BODY_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9._-]{2,}")
BODY_STOPWORDS = {
    "that", "this", "with", "from", "have", "been", "were", "will", "their", "about",
    "which", "when", "what", "into", "more", "than", "also", "some", "could", "would",
    "there", "these", "other", "such", "only", "most", "using", "based", "today",
    "announced", "company", "model", "models", "system", "research", "paper",
}


@dataclass
class SourceLink:
    source_slug: str
    source_name: str
    url: str
    title: str
    relationship: str  # 'primary' | 'related_coverage' | 'discussion' | 'code_repo'


@dataclass
class ClusteredItem:
    primary: RawFetchedItem
    external_id: str
    canonical_url: str
    content_hash: str
    duplicate_group_id: str
    content_quality_score: float
    extraction_status: str
    merged_metadata: dict[str, Any] = field(default_factory=dict)
    sources: list[SourceLink] = field(default_factory=list)


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def _extract_entities(text: str) -> set[str]:
    return {m.group(0).lower() for m in ENTITY_RE.finditer(text or "")}


def _extract_body_tokens(text: str) -> set[str]:
    tokens = BODY_TOKEN_RE.findall((text or "")[:1800].lower())
    return {t for t in tokens if t not in BODY_STOPWORDS and not t.isdigit()}


def _selection_rank(item: RawFetchedItem) -> tuple[int, int, int]:
    cat_score = CATEGORY_PRIORITY.get(item.source_category, 0)
    return (cat_score + item.priority_hint, len(item.raw_content), len(item.raw_snippet))


def _merge_metadata(target: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    merged = dict(target)
    for k, v in incoming.items():
        if k not in merged or not merged[k]:
            merged[k] = v
        elif isinstance(merged[k], list) and isinstance(v, list):
            seen = set(merged[k])
            merged[k] = merged[k] + [x for x in v if x not in seen]
        elif isinstance(merged[k], (int, float)) and isinstance(v, (int, float)):
            merged[k] = max(merged[k], v)
    return merged


def _infer_relationship(item: RawFetchedItem) -> str:
    if item.source_category == "community" or "news.ycombinator.com" in item.url:
        return "discussion"
    if item.source_category == "code" or item.item_type == "repo":
        return "code_repo"
    return "related_coverage"


def pre_dedup_exact_urls(items: list[RawFetchedItem]) -> list[RawFetchedItem]:
    """Collapse exact canonical URL / arXiv ID duplicates prior to full-text extraction."""
    buckets: dict[str, list[RawFetchedItem]] = {}
    for item in items:
        canonical = item.canonical_url or canonicalize_url(item.url)
        item.canonical_url = canonical
        key = f"arxiv:{item.arxiv_id}" if item.arxiv_id else f"url:{canonical}"
        buckets.setdefault(key, []).append(item)

    merged_list: list[RawFetchedItem] = []
    for group in buckets.values():
        group_sorted = sorted(group, key=_selection_rank, reverse=True)
        winner = group_sorted[0].model_copy(deep=True)
        extra_links: list[dict[str, str]] = []
        for other in group_sorted[1:]:
            winner.metadata = _merge_metadata(winner.metadata, other.metadata)
            if not winner.authors and other.authors:
                winner.authors = other.authors
            if len(other.raw_snippet) > len(winner.raw_snippet):
                winner.raw_snippet = other.raw_snippet
            if len(other.raw_content) > len(winner.raw_content):
                winner.raw_content = other.raw_content
            extra_links.append(
                {
                    "source_slug": other.source_slug,
                    "source_name": other.source_name,
                    "url": other.url,
                    "title": other.title,
                    "relationship": _infer_relationship(other),
                }
            )
            # Keep HN discussion link if winner isn't HN
            hn_url = other.metadata.get("hn_url")
            if hn_url and hn_url != other.url:
                extra_links.append(
                    {
                        "source_slug": other.source_slug,
                        "source_name": f"{other.source_name} Discussion",
                        "url": hn_url,
                        "title": other.title,
                        "relationship": "discussion",
                    }
                )
        if extra_links:
            existing = winner.metadata.get("_exact_links", [])
            winner.metadata["_exact_links"] = existing + extra_links
        # Also keep HF link or HN discussion link on single items
        if winner.metadata.get("hf_url") and winner.url != winner.metadata["hf_url"]:
            winner.metadata.setdefault("_exact_links", []).append(
                {
                    "source_slug": "hf-daily-papers",
                    "source_name": "Hugging Face Daily Papers",
                    "url": winner.metadata["hf_url"],
                    "title": winner.title,
                    "relationship": "related_coverage",
                }
            )
        if winner.metadata.get("code_url"):
            winner.metadata.setdefault("_exact_links", []).append(
                {
                    "source_slug": "paper-code",
                    "source_name": "Official Code",
                    "url": winner.metadata["code_url"],
                    "title": f"Code: {winner.title}",
                    "relationship": "code_repo",
                }
            )
        if winner.metadata.get("hn_url") and winner.url != winner.metadata["hn_url"]:
            winner.metadata.setdefault("_exact_links", []).append(
                {
                    "source_slug": winner.source_slug,
                    "source_name": "Hacker News Discussion",
                    "url": winner.metadata["hn_url"],
                    "title": winner.title,
                    "relationship": "discussion",
                }
            )
        merged_list.append(winner)

    return merged_list


def _are_near_duplicates(a: RawFetchedItem, b: RawFetchedItem) -> bool:
    """Detect whether two distinct URLs cover the same news announcement or paper."""
    if a.item_type != b.item_type:
        return False

    if a.arxiv_id and b.arxiv_id and a.arxiv_id == b.arxiv_id:
        return True

    title_sim = _jaccard(normalize_title_tokens(a.title), normalize_title_tokens(b.title))
    if title_sim >= 0.48:
        return True

    text_a = a.raw_content or a.raw_snippet
    text_b = b.raw_content or b.raw_snippet
    if len(text_a) >= 120 and len(text_b) >= 120:
        entities_a = _extract_entities(f"{a.title} {text_a}")
        entities_b = _extract_entities(f"{b.title} {text_b}")
        shared_entities = entities_a & entities_b
        body_sim = _jaccard(_extract_body_tokens(text_a), _extract_body_tokens(text_b))
        # Different headlines covering the exact same announcement share entities + strong body overlap
        if shared_entities and body_sim >= 0.34:
            return True
        if body_sim >= 0.48:
            return True

    return False


def cluster_and_deduplicate(
    items: list[RawFetchedItem],
    *,
    already_pre_deduped: bool = False,
) -> list[ClusteredItem]:
    """Group exact and near-duplicate items into consolidated story clusters."""
    deduped = items if already_pre_deduped else pre_dedup_exact_urls(items)

    clusters: list[list[RawFetchedItem]] = []
    for item in deduped:
        placed = False
        for cluster in clusters:
            if _are_near_duplicates(cluster[0], item):
                cluster.append(item)
                placed = True
                break
        if not placed:
            clusters.append([item])

    results: list[ClusteredItem] = []
    for cluster in clusters:
        cluster_sorted = sorted(cluster, key=_selection_rank, reverse=True)
        primary = cluster_sorted[0]

        canonical = primary.canonical_url or canonicalize_url(primary.url)
        external_id = compute_external_id(canonical, primary.arxiv_id)
        dup_group_id = hashlib.sha256(f"group:{external_id}".encode("utf-8")).hexdigest()[:16]

        merged_meta = dict(primary.metadata)
        exact_links = merged_meta.pop("_exact_links", [])

        quality_score, extraction_status = assess_content_quality(
            primary.title,
            primary.raw_content,
            primary.raw_snippet,
            primary.item_type,
        )
        content_hash = compute_content_hash(
            primary.title,
            primary.raw_content or primary.raw_snippet,
            canonical,
        )

        source_links: list[SourceLink] = [
            SourceLink(
                source_slug=primary.source_slug,
                source_name=primary.source_name,
                url=primary.url,
                title=primary.title,
                relationship="primary",
            )
        ]
        seen_urls = {primary.url}

        for link in exact_links:
            u = link.get("url", "")
            if u and u not in seen_urls:
                seen_urls.add(u)
                source_links.append(
                    SourceLink(
                        source_slug=link["source_slug"],
                        source_name=link["source_name"],
                        url=u,
                        title=link.get("title", ""),
                        relationship=link.get("relationship", "related_coverage"),
                    )
                )

        related_titles: list[str] = []
        for other in cluster_sorted[1:]:
            other_meta = dict(other.metadata)
            other_exact = other_meta.pop("_exact_links", [])
            merged_meta = _merge_metadata(merged_meta, other_meta)
            if other.url not in seen_urls:
                seen_urls.add(other.url)
                source_links.append(
                    SourceLink(
                        source_slug=other.source_slug,
                        source_name=other.source_name,
                        url=other.url,
                        title=other.title,
                        relationship=_infer_relationship(other),
                    )
                )
            if other.title != primary.title:
                related_titles.append(f"{other.source_name}: {other.title}")
            for link in other_exact:
                u = link.get("url", "")
                if u and u not in seen_urls:
                    seen_urls.add(u)
                    source_links.append(
                        SourceLink(
                            source_slug=link["source_slug"],
                            source_name=link["source_name"],
                            url=u,
                            title=link.get("title", ""),
                            relationship=link.get("relationship", "related_coverage"),
                        )
                    )

        if related_titles:
            merged_meta["related_headlines"] = related_titles

        results.append(
            ClusteredItem(
                primary=primary,
                external_id=external_id,
                canonical_url=canonical,
                content_hash=content_hash,
                duplicate_group_id=dup_group_id,
                content_quality_score=quality_score,
                extraction_status=extraction_status,
                merged_metadata=merged_meta,
                sources=source_links,
            )
        )

    return results
