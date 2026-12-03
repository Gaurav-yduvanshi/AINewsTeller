"""URL canonicalization, text normalization, and content hashing utilities."""

import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from bs4 import BeautifulSoup

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
    "source",
}

ARXIV_ID_RE = re.compile(r"(\d{4}\.\d{4,5})(?:v\d+)?", re.IGNORECASE)
WHITESPACE_RE = re.compile(r"\s+")
TITLE_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]")


def extract_arxiv_id(value: str) -> str | None:
    """Extract canonical arXiv identifier (without version suffix) from URL or ID string."""
    if not value:
        return None
    if "arxiv.org" in value.lower() or "huggingface.co/papers/" in value.lower() or re.fullmatch(
        r"\d{4}\.\d{4,5}(?:v\d+)?", value.strip()
    ):
        match = ARXIV_ID_RE.search(value)
        if match:
            return match.group(1)
    return None


def canonicalize_url(url: str) -> str:
    """Normalize URLs by stripping tracking params, fragments, and trailing slashes."""
    raw = (url or "").strip()
    if not raw:
        return ""

    arxiv_id = extract_arxiv_id(raw)
    if arxiv_id and "arxiv.org" in raw.lower():
        return f"https://arxiv.org/abs/{arxiv_id}"

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "https").lower()
    if scheme == "http" and parsed.netloc:
        # Preserve http only if explicitly needed? Normalizing http->https avoids duplicate splits.
        scheme = "https"

    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]

    path = re.sub(r"/+", "/", parsed.path or "/")
    if path != "/" and path.endswith("/"):
        path = path[:-1]

    cleaned_query_items = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_PARAMS
    ]
    cleaned_query_items.sort(key=lambda kv: kv[0])
    query = urlencode(cleaned_query_items)

    return urlunparse((scheme, netloc, path, "", query, ""))


def strip_html_to_text(raw_html: str) -> str:
    """Convert HTML snippet to clean whitespace-normalized plain text."""
    if not raw_html:
        return ""
    if "<" not in raw_html and ">" not in raw_html:
        return normalize_whitespace(raw_html)
    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator=" ")
    return normalize_whitespace(text)


def normalize_whitespace(text: str) -> str:
    """Collapse repeated whitespace and trim."""
    return WHITESPACE_RE.sub(" ", (text or "")).strip()


def normalize_title_tokens(title: str) -> set[str]:
    """Return meaningful lowercase tokens from a title for similarity matching."""
    stop_words = {
        "a", "an", "the", "and", "or", "for", "of", "in", "on", "to", "with",
        "by", "from", "at", "is", "are", "as", "new", "how", "why", "what",
        "announcing", "introducing", "ai",
    }
    cleaned = TITLE_NON_ALNUM_RE.sub(" ", (title or "").lower())
    return {tok for tok in cleaned.split() if len(tok) > 1 and tok not in stop_words}


def compute_content_hash(title: str, content: str, canonical_url: str = "") -> str:
    """Compute stable SHA-256 hash over normalized title and body text (or URL fallback)."""
    basis = normalize_whitespace(content) or normalize_whitespace(title) or canonical_url
    payload = f"{normalize_whitespace(title).lower()}||{basis}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_external_id(canonical_url: str, arxiv_id: str | None = None) -> str:
    """Compute unique external_id for deduplicated items."""
    key = f"arxiv:{arxiv_id}" if arxiv_id else f"url:{canonical_url}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()
