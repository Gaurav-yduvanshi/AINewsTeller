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
CLI_FLAG_RE = re.compile(r"(?:^|\s)--[a-z][a-z0-9-]{1,}")
TABLE_DIVIDER_RE = re.compile(r"\|\s*-{2,}\s*\|")
LAST_UPDATED_RE = re.compile(
    r"^(?:last\s+updated\s+[a-z]+\s+\d{1,2},?\s+\d{4}\s*)", re.IGNORECASE
)
INLINE_TABLE_CHUNK_RE = re.compile(r"\|\s*[^|\n]{1,80}(?:\|\s*[^|\n]{0,80}){2,}\|?")
INLINE_CLI_CHUNK_RE = re.compile(
    r"(?:\b(?:export\s+[A-Z_]+=|hf\s+endpoints\s+|python\s+-m\s+|sglang\.launch_server|vllm\s+serve|curl\s+-[A-Za-z])[^\n]*)"
)

CODE_LINE_PREFIXES = (
    "import ",
    "from ",
    "export ",
    "pip ",
    "uv ",
    "npm ",
    "npx ",
    "python ",
    "python3 ",
    "curl ",
    "docker ",
    "hf ",
    "git ",
    "$ ",
    "#!",
    "```",
    "{",
    "}",
)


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


def _is_code_or_table_line(line: str) -> bool:
    s = line.strip()
    if not s:
        return True
    if s.startswith("|") or s.count("|") >= 2 or TABLE_DIVIDER_RE.search(s):
        return True
    if s.endswith("\\"):
        return True
    lower = s.lower()
    if lower.startswith(CODE_LINE_PREFIXES):
        return True
    if '\\"' in s or " \\ " in s:
        return True
    if len(CLI_FLAG_RE.findall(s)) >= 2:
        return True
    if ("AutoModel" in s or "AutoProcessor" in s or "tokenizer." in s) and ("=" in s or "(" in s):
        return True
    return False


def strip_leading_title(text: str, title: str = "") -> str:
    """Remove duplicated headline prefix and 'Last updated ...' boilerplate."""
    cleaned = (text or "").strip()
    if title:
        t_clean = normalize_whitespace(title)
        if t_clean and cleaned.lower().startswith(t_clean.lower()):
            rest = cleaned[len(t_clean) :].lstrip(" .:-—|\n\t")
            if len(rest) >= 30:
                cleaned = rest
    cleaned = LAST_UPDATED_RE.sub("", cleaned).strip()
    if cleaned.lower().startswith("tldr;") or cleaned.lower().startswith("tldr:"):
        cleaned = cleaned[5:].strip()
    return cleaned


def clean_extracted_prose(
    raw_text: str,
    *,
    title: str = "",
    max_chars: int | None = None,
) -> str:
    """Strip Markdown tables, CLI/code snippets, backslashes, and truncate on sentence boundaries."""
    if not raw_text:
        return ""

    kept_lines: list[str] = []
    for raw_line in raw_text.splitlines():
        line = normalize_whitespace(raw_line)
        if _is_code_or_table_line(line):
            continue
        # Strip any inline Markdown table or CLI invocation embedded in a paragraph
        line = TABLE_DIVIDER_RE.sub(" ", line)
        line = INLINE_TABLE_CHUNK_RE.sub(" ", line)
        line = INLINE_CLI_CHUNK_RE.sub(" ", line)
        line = line.replace('\\"', '"').replace(" \\ ", " ")
        line = normalize_whitespace(line)
        if not line or _is_code_or_table_line(line):
            continue
        # Ensure heading-like lines don't glue straight onto the following sentence
        if kept_lines and kept_lines[-1] and kept_lines[-1][-1] not in ".!?:;":
            kept_lines[-1] = kept_lines[-1] + "."
        kept_lines.append(line)

    joined = normalize_whitespace(" ".join(kept_lines))
    joined = strip_leading_title(joined, title=title)
    if max_chars is not None and len(joined) > max_chars:
        sliced = joined[:max_chars]
        last_end = max(sliced.rfind(". "), sliced.rfind("! "), sliced.rfind("? "))
        if last_end > max_chars * 0.5:
            joined = sliced[: last_end + 1].strip()
        else:
            joined = sliced.rsplit(" ", 1)[0].strip()
    return joined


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
