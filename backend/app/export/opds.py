"""OPDS 1.2 Atom XML catalog generator for Android e-readers."""

from datetime import datetime, timezone
import html
from urllib.parse import urljoin

from app.schemas import ArchiveDateOut

EDITION_DESCRIPTIONS = [
    ("full", "Full Daily Edition", "Detailed AI World News, Research Papers, Interview Prep & Glossary."),
    ("news", "AI World News Edition", "Consolidated daily AI industry and lab announcements."),
    ("papers", "Research & Code Edition", "Daily arXiv papers, Hugging Face Daily Papers & GitHub AI repos."),
    ("interview", "Interview Prep Edition", "5-dimension interview radar, Level 1-3 Q&As, and concept glossary."),
]


def _esc(val: str) -> str:
    return html.escape(val, quote=True)


def _edition_href(date_str: str, edition: str, *, static_base_url: str | None) -> str:
    if static_base_url is not None:
        base = static_base_url.rstrip("/") + "/"
        parts = date_str.split("-")
        rel = (
            f"editions/{parts[0]}/{parts[1]}/{parts[2]}/{edition}.epub"
            if len(parts) == 3
            else f"editions/{date_str}/{edition}.epub"
        )
        return urljoin(base, rel)
    return f"/api/epub?date={date_str}&edition={edition}"


def _date_feed_href(date_str: str, *, static_base_url: str | None) -> str:
    if static_base_url is not None:
        base = static_base_url.rstrip("/") + "/"
        return urljoin(base, f"api/opds/{date_str}.xml")
    return f"/api/opds/{date_str}"


def build_opds_root_xml(
    dates: list[ArchiveDateOut],
    *,
    static_base_url: str | None = None,
) -> str:
    """Build root OPDS 1.2 catalog featuring latest editions + archive date navigation."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    self_href = (
        urljoin(static_base_url.rstrip("/") + "/", "api/opds.xml")
        if static_base_url is not None
        else "/api/opds"
    )

    entries: list[str] = []
    if dates:
        latest = dates[0]
        for edition, label, desc in EDITION_DESCRIPTIONS:
            href = _edition_href(latest.digest_date, edition, static_base_url=static_base_url)
            entries.append(
                "  <entry>\n"
                f"    <id>urn:ainews:{_esc(latest.digest_date)}:{_esc(edition)}</id>\n"
                f"    <title>{_esc(label)} — {_esc(latest.digest_date)}</title>\n"
                f"    <updated>{now_iso}</updated>\n"
                "    <author><name>ainews</name></author>\n"
                f"    <summary>{_esc(desc)}</summary>\n"
                f'    <link rel="http://opds-spec.org/acquisition" href="{_esc(href)}" type="application/epub+zip" />\n'
                "  </entry>"
            )

        for archive in dates[1:30]:
            sub_href = _date_feed_href(archive.digest_date, static_base_url=static_base_url)
            entries.append(
                "  <entry>\n"
                f"    <id>urn:ainews:archive:{_esc(archive.digest_date)}</id>\n"
                f"    <title>Archive Edition — {_esc(archive.digest_date)} ({archive.total} items)</title>\n"
                f"    <updated>{now_iso}</updated>\n"
                f"    <summary>News: {archive.news}, Papers: {archive.papers}, Interview: {archive.interview}</summary>\n"
                f'    <link rel="subsection" href="{_esc(sub_href)}" type="application/atom+xml;profile=opds-catalog;kind=acquisition" />\n'
                "  </entry>"
            )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<feed xmlns="http://www.w3.org/2005/Atom">\n'
        "  <id>urn:ainews:opds:root</id>\n"
        "  <title>ainews Daily AI Editions (OPDS)</title>\n"
        f"  <updated>{now_iso}</updated>\n"
        "  <author><name>ainews</name></author>\n"
        f'  <link rel="self" href="{_esc(self_href)}" type="application/atom+xml;profile=opds-catalog;kind=navigation" />\n'
        f'  <link rel="start" href="{_esc(self_href)}" type="application/atom+xml;profile=opds-catalog;kind=navigation" />\n'
        f"{chr(10).join(entries)}\n"
        "</feed>\n"
    )


def build_opds_date_xml(
    digest_date: str,
    *,
    static_base_url: str | None = None,
) -> str:
    """Build acquisition OPDS 1.2 feed for a single digest date."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    self_href = _date_feed_href(digest_date, static_base_url=static_base_url)
    root_href = (
        urljoin(static_base_url.rstrip("/") + "/", "api/opds.xml")
        if static_base_url is not None
        else "/api/opds"
    )

    entries = []
    for edition, label, desc in EDITION_DESCRIPTIONS:
        href = _edition_href(digest_date, edition, static_base_url=static_base_url)
        entries.append(
            "  <entry>\n"
            f"    <id>urn:ainews:{_esc(digest_date)}:{_esc(edition)}</id>\n"
            f"    <title>{_esc(label)} — {_esc(digest_date)}</title>\n"
            f"    <updated>{now_iso}</updated>\n"
            "    <author><name>ainews</name></author>\n"
            f"    <summary>{_esc(desc)}</summary>\n"
            f'    <link rel="http://opds-spec.org/acquisition" href="{_esc(href)}" type="application/epub+zip" />\n'
            "  </entry>"
        )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<feed xmlns="http://www.w3.org/2005/Atom">\n'
        f"  <id>urn:ainews:opds:{_esc(digest_date)}</id>\n"
        f"  <title>ainews Edition — {_esc(digest_date)}</title>\n"
        f"  <updated>{now_iso}</updated>\n"
        "  <author><name>ainews</name></author>\n"
        f'  <link rel="self" href="{_esc(self_href)}" type="application/atom+xml;profile=opds-catalog;kind=acquisition" />\n'
        f'  <link rel="start" href="{_esc(root_href)}" type="application/atom+xml;profile=opds-catalog;kind=navigation" />\n'
        f"{chr(10).join(entries)}\n"
        "</feed>\n"
    )
