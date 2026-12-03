"""Parallel async fetchers for RSS, Hacker News, arXiv, Hugging Face Papers, and GitHub AI repos."""

import asyncio
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
import logging
from typing import Any
import xml.etree.ElementTree as ET

import feedparser
import httpx
import trafilatura

from app.config import Settings
from app.ingestion.normalizer import (
    canonicalize_url,
    clean_extracted_prose,
    extract_arxiv_id,
    normalize_whitespace,
    strip_html_to_text,
)
from app.schemas import RawFetchedItem

logger = logging.getLogger(__name__)

USER_AGENT = "ainews-bot/0.1 (+https://github.com/ainews; personal AI digest)"
ARXIV_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
}


def _parse_datetime_iso(raw_dt: str | None, fallback_struct: Any = None) -> str:
    """Parse common RSS/ISO dates into UTC ISO-8601 string."""
    if fallback_struct is not None:
        try:
            dt = datetime(*fallback_struct[:6], tzinfo=timezone.utc)
            return dt.isoformat()
        except Exception:
            pass
    if raw_dt:
        cleaned = raw_dt.strip()
        try:
            dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat()
        except Exception:
            pass
        try:
            dt = parsedate_to_datetime(cleaned)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat()
        except Exception:
            pass
    return datetime.now(timezone.utc).isoformat()


async def _get_with_retry(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    retries: int = 1,
) -> httpx.Response:
    """Perform HTTP GET with one retry on transient transport/5xx errors."""
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code >= 500 and attempt < retries:
                await asyncio.sleep(0.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                await asyncio.sleep(0.5 * (attempt + 1))
    assert last_exc is not None
    raise last_exc


def parse_rss_bytes(
    data: bytes,
    source_slug: str,
    source_name: str,
    source_category: str,
    limit: int,
) -> list[RawFetchedItem]:
    """Parse RSS or Atom XML payload into RawFetchedItem records."""
    parsed = feedparser.parse(data)
    items: list[RawFetchedItem] = []
    priority = 2 if source_category == "lab_blog" else 0

    for entry in parsed.entries[:limit]:
        title = normalize_whitespace(getattr(entry, "title", ""))
        link = (getattr(entry, "link", "") or "").strip()
        if not title or not link:
            continue

        raw_html = ""
        if getattr(entry, "content", None):
            raw_html = entry.content[0].get("value", "")
        elif getattr(entry, "summary", None):
            raw_html = entry.summary
        elif getattr(entry, "description", None):
            raw_html = entry.description

        snippet = clean_extracted_prose(strip_html_to_text(raw_html), title=title, max_chars=2000)
        authors = normalize_whitespace(getattr(entry, "author", "") or "")
        published = _parse_datetime_iso(
            getattr(entry, "published", None) or getattr(entry, "updated", None),
            getattr(entry, "published_parsed", None) or getattr(entry, "updated_parsed", None),
        )
        canonical = canonicalize_url(link)
        arxiv_id = extract_arxiv_id(canonical)
        item_type = "paper" if arxiv_id else "news"

        items.append(
            RawFetchedItem(
                source_slug=source_slug,
                source_name=source_name,
                source_category=source_category,
                item_type=item_type,
                title=title,
                url=link,
                canonical_url=canonical,
                authors=authors,
                published_at=published,
                raw_snippet=snippet[:2000],
                raw_content=snippet if len(snippet) >= 500 else "",
                arxiv_id=arxiv_id,
                priority_hint=priority,
            )
        )
    return items


def parse_arxiv_xml(
    xml_text: str,
    source_slug: str,
    source_name: str,
    limit: int,
) -> list[RawFetchedItem]:
    """Parse arXiv Atom API response into RawFetchedItem paper records."""
    root = ET.fromstring(xml_text)
    items: list[RawFetchedItem] = []

    for entry in root.findall("atom:entry", ARXIV_NS)[:limit]:
        entry_id = (entry.findtext("atom:id", default="", namespaces=ARXIV_NS) or "").strip()
        title = normalize_whitespace(entry.findtext("atom:title", default="", namespaces=ARXIV_NS))
        summary = normalize_whitespace(entry.findtext("atom:summary", default="", namespaces=ARXIV_NS))
        published = _parse_datetime_iso(entry.findtext("atom:published", default="", namespaces=ARXIV_NS))

        authors = ", ".join(
            normalize_whitespace(a.findtext("atom:name", default="", namespaces=ARXIV_NS))
            for a in entry.findall("atom:author", ARXIV_NS)
            if a.findtext("atom:name", default="", namespaces=ARXIV_NS)
        )
        categories = [
            el.attrib.get("term", "")
            for el in entry.findall("atom:category", ARXIV_NS)
            if el.attrib.get("term")
        ]

        pdf_url = ""
        for link_el in entry.findall("atom:link", ARXIV_NS):
            if link_el.attrib.get("title") == "pdf" or link_el.attrib.get("type") == "application/pdf":
                pdf_url = link_el.attrib.get("href", "")
                break

        arxiv_id = extract_arxiv_id(entry_id)
        if not title or not entry_id:
            continue
        canonical = f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else canonicalize_url(entry_id)
        if not pdf_url and arxiv_id:
            pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"

        items.append(
            RawFetchedItem(
                source_slug=source_slug,
                source_name=source_name,
                source_category="research",
                item_type="paper",
                title=title,
                url=canonical,
                canonical_url=canonical,
                authors=authors,
                published_at=published,
                raw_snippet=summary,
                raw_content=summary,
                arxiv_id=arxiv_id,
                priority_hint=3,
                metadata={
                    "arxiv_id": arxiv_id,
                    "pdf_url": pdf_url,
                    "arxiv_categories": categories,
                },
            )
        )
    return items


def parse_hf_daily_papers(
    payload: Any,
    source_slug: str,
    source_name: str,
    limit: int,
) -> list[RawFetchedItem]:
    """Parse Hugging Face Daily Papers API JSON payload."""
    if not isinstance(payload, list):
        return []

    items: list[RawFetchedItem] = []
    for row in payload[:limit]:
        paper = row.get("paper") if isinstance(row, dict) and isinstance(row.get("paper"), dict) else row
        if not isinstance(paper, dict):
            continue

        paper_id = str(paper.get("id") or "").strip()
        title = normalize_whitespace(str(paper.get("title") or row.get("title") or ""))
        summary = normalize_whitespace(str(paper.get("summary") or row.get("summary") or ""))
        if not title or not paper_id:
            continue

        arxiv_id = extract_arxiv_id(paper_id)
        canonical = f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else f"https://huggingface.co/papers/{paper_id}"
        hf_url = f"https://huggingface.co/papers/{paper_id}"

        raw_authors = paper.get("authors") or []
        authors = ", ".join(
            normalize_whitespace(a.get("name", ""))
            for a in raw_authors
            if isinstance(a, dict) and a.get("name")
        )
        upvotes = int(paper.get("upvotes") or row.get("upvotes") or 0)
        github_repo = str(paper.get("githubRepo") or row.get("githubRepo") or "").strip()
        project_page = str(paper.get("projectPage") or "").strip()
        published = _parse_datetime_iso(paper.get("publishedAt") or row.get("publishedAt"))

        items.append(
            RawFetchedItem(
                source_slug=source_slug,
                source_name=source_name,
                source_category="research",
                item_type="paper",
                title=title,
                url=hf_url,
                canonical_url=canonical,
                authors=authors,
                published_at=published,
                raw_snippet=summary,
                raw_content=summary,
                arxiv_id=arxiv_id,
                priority_hint=4,
                metadata={
                    "arxiv_id": arxiv_id,
                    "hf_url": hf_url,
                    "hf_upvotes": upvotes,
                    "pdf_url": f"https://arxiv.org/pdf/{arxiv_id}.pdf" if arxiv_id else "",
                    "code_url": github_repo,
                    "project_page": project_page,
                },
            )
        )
    return items


def parse_hn_algolia(
    payload: Any,
    source_slug: str,
    source_name: str,
    limit: int,
) -> list[RawFetchedItem]:
    """Parse Hacker News Algolia search response."""
    hits = payload.get("hits", []) if isinstance(payload, dict) else []
    items: list[RawFetchedItem] = []

    for hit in hits[:limit]:
        title = normalize_whitespace(str(hit.get("title") or ""))
        object_id = str(hit.get("objectID") or "").strip()
        hn_url = f"https://news.ycombinator.com/item?id={object_id}" if object_id else ""
        url = str(hit.get("url") or hn_url).strip()
        if not title or not url:
            continue

        canonical = canonicalize_url(url)
        arxiv_id = extract_arxiv_id(canonical)
        points = int(hit.get("points") or 0)
        comments = int(hit.get("num_comments") or 0)
        story_text = strip_html_to_text(str(hit.get("story_text") or ""))

        items.append(
            RawFetchedItem(
                source_slug=source_slug,
                source_name=source_name,
                source_category="community",
                item_type="paper" if arxiv_id else "news",
                title=title,
                url=url,
                canonical_url=canonical,
                authors=str(hit.get("author") or ""),
                published_at=_parse_datetime_iso(hit.get("created_at")),
                raw_snippet=story_text,
                raw_content=story_text if len(story_text) >= 400 else "",
                arxiv_id=arxiv_id,
                priority_hint=1,
                metadata={
                    "hn_url": hn_url,
                    "hn_points": points,
                    "hn_comments": comments,
                },
            )
        )
    return items


def parse_github_repos(
    payload: Any,
    source_slug: str,
    source_name: str,
    limit: int,
) -> list[RawFetchedItem]:
    """Parse GitHub Search API repositories into 'repo' items."""
    repos = payload.get("items", []) if isinstance(payload, dict) else []
    items: list[RawFetchedItem] = []

    for repo in repos[:limit]:
        full_name = str(repo.get("full_name") or "").strip()
        html_url = str(repo.get("html_url") or "").strip()
        if not full_name or not html_url:
            continue

        desc = normalize_whitespace(str(repo.get("description") or ""))
        topics = repo.get("topics") or []
        language = str(repo.get("language") or "Unknown")
        stars = int(repo.get("stargazers_count") or 0)
        updated_at = _parse_datetime_iso(repo.get("pushed_at") or repo.get("updated_at"))

        summary_text = (
            f"{full_name}: {desc}. Primary language: {language}. "
            f"Community signal: {stars} GitHub stars (reflects community interest, not research quality)."
        )
        if topics:
            summary_text += f" Topics: {', '.join(topics[:8])}."

        items.append(
            RawFetchedItem(
                source_slug=source_slug,
                source_name=source_name,
                source_category="code",
                item_type="repo",
                title=full_name,
                url=html_url,
                canonical_url=canonicalize_url(html_url),
                authors=str((repo.get("owner") or {}).get("login") or ""),
                published_at=updated_at,
                raw_snippet=desc,
                raw_content=summary_text,
                priority_hint=1,
                metadata={
                    "github_stars": stars,
                    "language": language,
                    "github_topics": topics[:10],
                    "forks": int(repo.get("forks_count") or 0),
                    "signal_note": "github_stars reflect community interest, not research quality",
                },
            )
        )
    return items


async def fetch_source_items(
    client: httpx.AsyncClient,
    source_row: dict[str, Any],
    settings: Settings,
) -> list[RawFetchedItem]:
    """Fetch and parse items from a single configured source."""
    slug = source_row["slug"]
    name = source_row["name"]
    source_type = source_row["source_type"]
    url = source_row["url"]
    category = source_row["category"]

    if source_type == "rss":
        resp = await _get_with_retry(client, url)
        return parse_rss_bytes(resp.content, slug, name, category, settings.max_articles_per_source)

    if source_type == "arxiv":
        resp = await _get_with_retry(client, url)
        return parse_arxiv_xml(resp.text, slug, name, settings.max_arxiv_papers)

    if source_type == "hf_papers":
        resp = await _get_with_retry(client, url)
        return parse_hf_daily_papers(resp.json(), slug, name, settings.max_arxiv_papers)

    if source_type == "hn":
        resp = await _get_with_retry(client, url)
        return parse_hn_algolia(resp.json(), slug, name, settings.max_articles_per_source)

    if source_type == "github":
        since = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
        params = {
            "q": f"(topic:llm OR topic:ai-agents OR topic:rag OR topic:vllm) pushed:>{since}",
            "sort": "stars",
            "order": "desc",
            "per_page": settings.max_github_repos,
        }
        headers = {"Accept": "application/vnd.github+json"}
        resp = await _get_with_retry(client, url, params=params, headers=headers)
        return parse_github_repos(resp.json(), slug, name, settings.max_github_repos)

    raise ValueError(f"Unsupported source_type: {source_type}")


async def extract_full_text_for_items(
    client: httpx.AsyncClient,
    items: list[RawFetchedItem],
    settings: Settings,
    concurrency: int = 16,
) -> None:
    """Populate raw_content via trafilatura for news items lacking full body text."""
    if not settings.extract_full_text:
        return

    sem = asyncio.Semaphore(concurrency)

    async def _enrich_one(item: RawFetchedItem) -> None:
        if item.item_type != "news" or len(item.raw_content) >= 500:
            return
        if "news.ycombinator.com/item" in item.url:
            return
        async with sem:
            try:
                resp = await client.get(item.url, follow_redirects=True, timeout=8.0)
                if resp.status_code != 200:
                    return
                content_type = resp.headers.get("content-type", "").lower()
                if "html" not in content_type and "xml" not in content_type:
                    return
                extracted = await asyncio.to_thread(
                    trafilatura.extract,
                    resp.text,
                    include_comments=False,
                    include_tables=False,
                )
                if extracted:
                    cleaned = clean_extracted_prose(
                        extracted,
                        title=item.title,
                        max_chars=settings.max_content_chars,
                    )
                    if len(cleaned) > len(item.raw_content):
                        item.raw_content = cleaned
            except Exception as exc:
                logger.debug("Full-text extraction failed for %s: %s", item.url, exc)

    await asyncio.gather(*(_enrich_one(item) for item in items))
