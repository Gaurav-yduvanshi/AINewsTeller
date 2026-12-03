"""Pure-Python EPUB 3.0 builder and historical edition archiver."""

from dataclasses import dataclass
from datetime import datetime, timezone
import html
import io
import json
from pathlib import Path
import re
from typing import Any, Literal
import uuid
import zipfile

from app.config import Settings
from app.db.database import Database
from app.ingestion.service import _row_to_item_out, current_digest_date
from app.schemas import InterviewQuestionOut, ItemOut, ItemSourceOut

EditionKind = Literal["full", "news", "papers", "interview", "bookmarked"]

XML_INVALID_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

EPUB_CSS = """
body {
  font-family: Georgia, "Times New Roman", serif;
  line-height: 1.55;
  margin: 1.2em;
  color: #1e293b;
}
h1, h2, h3, h4 {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  color: #0f172a;
  line-height: 1.25;
}
h1 { font-size: 1.55em; margin-bottom: 0.4em; border-bottom: 2px solid #10b981; padding-bottom: 0.25em; }
h2 { font-size: 1.18em; margin-top: 1.2em; }
h3 { font-size: 1.02em; margin-top: 1em; }
.meta { font-size: 0.85em; color: #475569; margin-bottom: 1em; }
.badge {
  display: inline-block;
  padding: 0.15em 0.5em;
  border: 1px solid #cbd5e1;
  border-radius: 4px;
  font-size: 0.8em;
  margin-right: 0.4em;
}
.callout {
  background-color: #f1f5f9;
  border-left: 4px solid #10b981;
  padding: 0.75em 1em;
  margin: 1em 0;
}
.qa-box {
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  padding: 0.8em 1em;
  margin: 0.9em 0;
}
.qa-meta { font-size: 0.8em; color: #047857; font-weight: bold; margin-bottom: 0.3em; }
.notice {
  border: 1px solid #f59e0b;
  background-color: #fffbeb;
  padding: 0.6em 0.9em;
  margin: 0.8em 0;
  font-size: 0.9em;
}
ul, ol { padding-left: 1.3em; }
li { margin-bottom: 0.35em; }
a { color: #0369a1; word-break: break-all; }
""".strip()


@dataclass
class _Chapter:
    chap_id: str
    filename: str
    title: str
    section: str
    xhtml: str


def _clean_text(value: Any) -> str:
    return XML_INVALID_CHARS_RE.sub("", str(value or ""))


def _esc(value: Any) -> str:
    return html.escape(_clean_text(value), quote=True)


def _wrap_xhtml(title: str, body_html: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE html>\n'
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="en" lang="en">\n'
        "<head>\n"
        '  <meta charset="UTF-8" />\n'
        f"  <title>{_esc(title)}</title>\n"
        '  <link rel="stylesheet" type="text/css" href="styles.css" />\n'
        "</head>\n"
        "<body>\n"
        f"{body_html}\n"
        "</body>\n"
        "</html>\n"
    )


def _render_detailed_fields(item: ItemOut) -> str:
    parts: list[str] = []
    for k, v in (item.summary_detailed or {}).items():
        if not v or (isinstance(v, list) and len(v) == 0):
            continue
        heading = _esc(k.replace("_", " ").title())
        if k == "limitations_or_gap_notice":
            parts.append(f'<div class="notice"><strong>Notice:</strong> {_esc(v)}</div>')
        elif isinstance(v, list):
            li_html = "\n".join(f"  <li>{_esc(entry)}</li>" for entry in v)
            parts.append(f"<h3>{heading}</h3>\n<ul>\n{li_html}\n</ul>")
        else:
            parts.append(f"<h3>{heading}</h3>\n<p>{_esc(v)}</p>")
    return "\n".join(parts)


def _render_news_or_paper_chapter(chap_id: str, filename: str, section: str, item: ItemOut) -> _Chapter:
    meta_bits = [item.source_name, item.digest_date, item.enrichment_mode]
    if item.authors:
        meta_bits.append(item.authors)
    topics_html = " ".join(f'<span class="badge">{_esc(t)}</span>' for t in item.topics)
    details_html = _render_detailed_fields(item)

    related_html = ""
    if item.related_sources:
        links = "\n".join(
            f'  <li><strong>{_esc(s.source_name)}</strong> ({_esc(s.relationship)}): '
            f'<a href="{_esc(s.url)}">{_esc(s.url)}</a></li>'
            for s in item.related_sources
        )
        related_html = f"<h3>Sources &amp; Related Coverage</h3>\n<ul>\n{links}\n</ul>"

    body = (
        f'<div class="meta">{_esc(section)}</div>\n'
        f"<h1>{_esc(item.title)}</h1>\n"
        f'<div class="meta">{_esc(" · ".join(meta_bits))}</div>\n'
        f"<div>{topics_html}</div>\n"
        f'<div class="callout"><strong>Summary:</strong> {_esc(item.summary_short)}</div>\n'
        f"{details_html}\n"
        f"{related_html}\n"
        f'<p class="meta">Primary URL: <a href="{_esc(item.url)}">{_esc(item.url)}</a></p>'
    )
    return _Chapter(
        chap_id=chap_id,
        filename=filename,
        title=item.title,
        section=section,
        xhtml=_wrap_xhtml(item.title, body),
    )


def _render_interview_chapter(
    chap_id: str,
    filename: str,
    item: ItemOut,
    questions: list[InterviewQuestionOut],
) -> _Chapter:
    rubric_bits = " · ".join(
        f"{k.replace('_', ' ').title()}: {v:.1f}" for k, v in (item.rubric or {}).items()
    )
    concepts_html = " ".join(f'<span class="badge">{_esc(c)}</span>' for c in item.key_concepts)

    qa_blocks: list[str] = []
    for idx, q in enumerate(questions, start=1):
        fw_li = "\n".join(f"    <li>{_esc(pt)}</li>" for pt in q.answer_framework)
        follow = (
            f'<p><strong>Follow-up Probe:</strong> {_esc(q.follow_up)}</p>' if q.follow_up else ""
        )
        qa_blocks.append(
            '<div class="qa-box">\n'
            f'  <div class="qa-meta">Q{idx} · {_esc(q.track)} · Level: {_esc(q.level.upper())} · {_esc(q.difficulty)}</div>\n'
            f"  <p><strong>{_esc(q.question)}</strong></p>\n"
            f"  <p><em>Answer Framework:</em></p>\n"
            f"  <ul>\n{fw_li}\n  </ul>\n"
            f"  {follow}\n"
            "</div>"
        )

    sys_angle = (
        f'<div class="callout"><strong>System Design &amp; Trade-offs:</strong> {_esc(item.system_design_angle)}</div>'
        if item.system_design_angle
        else ""
    )

    body = (
        '<div class="meta">Part III · Interview Prep Radar</div>\n'
        f"<h1>{_esc(item.title)}</h1>\n"
        f'<div class="meta">Interview Score: <strong>{item.interview_score:.1f}/10</strong> '
        f"({_esc(item.score_source)}) · Tracks: {_esc(', '.join(item.interview_tracks))}</div>\n"
        f'<div class="meta">{_esc(rubric_bits)}</div>\n'
        f"<div>{concepts_html}</div>\n"
        f'<div class="callout"><strong>Why Interviewers Care:</strong> {_esc(item.why_interviewers_care)}</div>\n'
        f"{sys_angle}\n"
        "<h2>Preparation Questions (Levels 1–3)</h2>\n"
        f"{''.join(qa_blocks)}"
    )
    return _Chapter(
        chap_id=chap_id,
        filename=filename,
        title=f"Interview: {item.title}",
        section="Part III · Interview Prep Radar",
        xhtml=_wrap_xhtml(f"Interview: {item.title}", body),
    )


def build_epub_bytes(
    *,
    digest_date: str,
    edition: EditionKind,
    items: list[ItemOut],
    questions_by_item: dict[int, list[InterviewQuestionOut]],
) -> bytes:
    """Build a valid EPUB 3.0 archive in memory and return its raw bytes."""
    if edition == "news":
        filtered = [i for i in items if i.item_type == "news"]
    elif edition == "papers":
        filtered = [i for i in items if i.item_type in ("paper", "repo")]
    elif edition == "interview":
        filtered = [i for i in items if i.interview_score >= 6.0 or questions_by_item.get(i.id)]
    elif edition == "bookmarked":
        filtered = [i for i in items if i.is_bookmarked]
    else:
        filtered = list(items)

    edition_titles = {
        "full": f"ainews Daily Edition — {digest_date}",
        "news": f"ainews AI World News — {digest_date}",
        "papers": f"ainews Research & Code — {digest_date}",
        "interview": f"ainews Interview Prep Edition — {digest_date}",
        "bookmarked": f"ainews Saved Collection — {digest_date}",
    }
    book_title = edition_titles.get(edition, f"ainews — {digest_date}")

    news_items = [i for i in filtered if i.item_type == "news"]
    paper_items = [i for i in filtered if i.item_type in ("paper", "repo")]
    interview_items = sorted(
        [i for i in filtered if i.interview_score >= 6.0 or questions_by_item.get(i.id)],
        key=lambda x: x.interview_score,
        reverse=True,
    )

    chapters: list[_Chapter] = []

    # Cover & Executive Highlights
    highlights = sorted(filtered, key=lambda x: x.importance_score, reverse=True)[:3]
    hl_html = (
        "\n".join(
            f"<li><strong>{_esc(h.title)}</strong> ({_esc(h.source_name)}) — {_esc(h.summary_short)}</li>"
            for h in highlights
        )
        if highlights
        else "<li>No items included in this edition yet.</li>"
    )
    cover_body = (
        f"<h1>{_esc(book_title)}</h1>\n"
        '<p class="meta"><em>Understand the AI world. Explore groundbreaking research. '
        "Prepare for the interviews of tomorrow.</em></p>\n"
        '<div class="callout">\n'
        f"  <strong>Edition Summary:</strong> {len(news_items)} AI World News · "
        f"{len(paper_items)} Research &amp; Code · {len(interview_items)} Interview Briefings\n"
        "</div>\n"
        "<h2>Top Highlights</h2>\n"
        f"<ol>\n{hl_html}\n</ol>"
    )
    chapters.append(
        _Chapter(
            chap_id="ch_cover",
            filename="cover.xhtml",
            title="Cover & Daily Highlights",
            section="Front Matter",
            xhtml=_wrap_xhtml(book_title, cover_body),
        )
    )

    # Part I: News
    if edition in ("full", "news", "bookmarked"):
        for idx, item in enumerate(news_items, start=1):
            chapters.append(
                _render_news_or_paper_chapter(
                    f"ch_news_{idx:03d}",
                    f"news_{idx:03d}.xhtml",
                    "Part I · AI World News",
                    item,
                )
            )

    # Part II: Papers & Repos
    if edition in ("full", "papers", "bookmarked"):
        for idx, item in enumerate(paper_items, start=1):
            chapters.append(
                _render_news_or_paper_chapter(
                    f"ch_paper_{idx:03d}",
                    f"paper_{idx:03d}.xhtml",
                    "Part II · Research & Code",
                    item,
                )
            )

    # Part III: Interview Prep Radar
    if edition in ("full", "interview", "bookmarked"):
        for idx, item in enumerate(interview_items, start=1):
            qs = questions_by_item.get(item.id, [])
            chapters.append(
                _render_interview_chapter(
                    f"ch_iq_{idx:03d}",
                    f"interview_{idx:03d}.xhtml",
                    item,
                    qs,
                )
            )

    # Glossary of Technical Concepts
    concept_map: dict[str, list[str]] = {}
    for item in filtered:
        for concept in item.key_concepts:
            concept_map.setdefault(concept, []).append(item.title)

    if concept_map:
        glossary_items = "\n".join(
            f"<li><strong>{_esc(concept)}</strong> — Referenced in: {_esc('; '.join(titles[:3]))}</li>"
            for concept, titles in sorted(concept_map.items())
        )
    else:
        glossary_items = "<li>No technical concepts indexed in this edition.</li>"

    chapters.append(
        _Chapter(
            chap_id="ch_glossary",
            filename="glossary.xhtml",
            title="Glossary of Technical Concepts",
            section="Appendices",
            xhtml=_wrap_xhtml(
                "Glossary of Technical Concepts",
                f"<h1>Glossary of Technical Concepts</h1>\n<ul>\n{glossary_items}\n</ul>",
            ),
        )
    )

    # References & Related Coverage
    ref_rows: list[str] = []
    for item in filtered:
        urls = item.related_sources or []
        if urls:
            for src in urls:
                ref_rows.append(
                    f'<li><strong>{_esc(item.title)}</strong> ({_esc(src.source_name)}, {_esc(src.relationship)}): '
                    f'<a href="{_esc(src.url)}">{_esc(src.url)}</a></li>'
                )
        else:
            ref_rows.append(
                f'<li><strong>{_esc(item.title)}</strong> ({_esc(item.source_name)}): '
                f'<a href="{_esc(item.url)}">{_esc(item.url)}</a></li>'
            )
    refs_html = "\n".join(ref_rows) if ref_rows else "<li>No references in this edition.</li>"
    chapters.append(
        _Chapter(
            chap_id="ch_references",
            filename="references.xhtml",
            title="References & Original Sources",
            section="Appendices",
            xhtml=_wrap_xhtml(
                "References & Original Sources",
                f"<h1>References &amp; Original Sources</h1>\n<ul>\n{refs_html}\n</ul>",
            ),
        )
    )

    # Build EPUB 3.0 nav.xhtml & EPUB 2 toc.ncx
    nav_links = "\n".join(
        f'      <li><a href="{_esc(ch.filename)}">{_esc(ch.title)}</a></li>'
        for ch in chapters
    )
    nav_xhtml = _wrap_xhtml(
        "Table of Contents",
        '<nav epub:type="toc" id="toc">\n'
        "  <h1>Table of Contents</h1>\n"
        f"  <ol>\n{nav_links}\n  </ol>\n"
        "</nav>",
    )

    book_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"ainews:{digest_date}:{edition}"))
    modified_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    nav_points = "\n".join(
        f'    <navPoint id="np_{idx}" playOrder="{idx}">\n'
        f"      <navLabel><text>{_esc(ch.title)}</text></navLabel>\n"
        f'      <content src="{_esc(ch.filename)}" />\n'
        "    </navPoint>"
        for idx, ch in enumerate(chapters, start=1)
    )
    toc_ncx = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
        "  <head>\n"
        f'    <meta name="dtb:uid" content="urn:uuid:{book_uuid}" />\n'
        '    <meta name="dtb:depth" content="1" />\n'
        '    <meta name="dtb:totalPageCount" content="0" />\n'
        '    <meta name="dtb:maxPageNumber" content="0" />\n'
        "  </head>\n"
        f"  <docTitle><text>{_esc(book_title)}</text></docTitle>\n"
        f"  <navMap>\n{nav_points}\n  </navMap>\n"
        "</ncx>\n"
    )

    manifest_items = [
        '    <item id="css_main" href="styles.css" media-type="text/css" />',
        '    <item id="nav_doc" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav" />',
        '    <item id="ncx_doc" href="toc.ncx" media-type="application/x-dtbncx+xml" />',
    ] + [
        f'    <item id="{_esc(ch.chap_id)}" href="{_esc(ch.filename)}" media-type="application/xhtml+xml" />'
        for ch in chapters
    ]
    spine_items = [f'    <itemref idref="{_esc(ch.chap_id)}" />' for ch in chapters]

    package_opf = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="pub-id" xml:lang="en">\n'
        '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
        f'    <dc:identifier id="pub-id">urn:uuid:{book_uuid}</dc:identifier>\n'
        f"    <dc:title>{_esc(book_title)}</dc:title>\n"
        "    <dc:creator>ainews</dc:creator>\n"
        "    <dc:language>en</dc:language>\n"
        f"    <dc:date>{_esc(digest_date)}</dc:date>\n"
        f'    <meta property="dcterms:modified">{modified_utc}</meta>\n'
        "  </metadata>\n"
        "  <manifest>\n"
        f"{chr(10).join(manifest_items)}\n"
        "  </manifest>\n"
        '  <spine toc="ncx_doc">\n'
        f"{chr(10).join(spine_items)}\n"
        "  </spine>\n"
        "</package>\n"
    )

    container_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
        "  <rootfiles>\n"
        '    <rootfile full-path="OEBPS/package.opf" media-type="application/oebps-package+xml" />\n'
        "  </rootfiles>\n"
        "</container>\n"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w") as zf:
        # EPUB spec requires mimetype to be the first entry and stored uncompressed
        zf.writestr("mimetype", b"application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/package.opf", package_opf.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/toc.ncx", toc_ncx.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/styles.css", EPUB_CSS.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        for ch in chapters:
            zf.writestr(f"OEBPS/{ch.filename}", ch.xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)

    return buf.getvalue()


async def load_edition_data(
    db: Database,
    settings: Settings,
    *,
    digest_date: str | None = None,
) -> tuple[str, list[ItemOut], dict[int, list[InterviewQuestionOut]]]:
    """Load items, related_sources, and interview_questions for a digest date."""
    async with db.connect() as conn:
        target_date = digest_date
        if not target_date:
            cur = await conn.execute("SELECT digest_date FROM items ORDER BY digest_date DESC LIMIT 1")
            latest = await cur.fetchone()
            target_date = latest["digest_date"] if latest else current_digest_date(settings)

        cur = await conn.execute(
            """
            SELECT * FROM items
            WHERE digest_date = ?
            ORDER BY importance_score DESC, interview_score DESC, published_at DESC
            """,
            (target_date,),
        )
        rows = await cur.fetchall()
        item_ids = [int(r["id"]) for r in rows]
        sources_map: dict[int, list[ItemSourceOut]] = {iid: [] for iid in item_ids}
        questions_map: dict[int, list[InterviewQuestionOut]] = {iid: [] for iid in item_ids}

        if item_ids:
            placeholders = ",".join("?" for _ in item_ids)
            s_cur = await conn.execute(
                f"SELECT * FROM item_sources WHERE item_id IN ({placeholders}) ORDER BY id ASC",
                item_ids,
            )
            for s in await s_cur.fetchall():
                sources_map[int(s["item_id"])].append(
                    ItemSourceOut(
                        id=int(s["id"]),
                        source_slug=s["source_slug"],
                        source_name=s["source_name"],
                        url=s["url"],
                        title=s["title"],
                        relationship=s["relationship"],
                        discovered_at=s["discovered_at"],
                    )
                )

            q_cur = await conn.execute(
                f"""
                SELECT q.*,
                       i.title AS item_title,
                       i.item_type AS item_type,
                       i.url AS item_url,
                       i.digest_date AS digest_date,
                       i.interview_score AS interview_score,
                       i.enrichment_mode AS enrichment_mode
                FROM interview_questions q
                JOIN items i ON i.id = q.item_id
                WHERE q.item_id IN ({placeholders})
                ORDER BY CASE q.level WHEN 'understand' THEN 0 WHEN 'explain' THEN 1 ELSE 2 END, q.id ASC
                """,
                item_ids,
            )
            for qr in await q_cur.fetchall():
                questions_map[int(qr["item_id"])].append(
                    InterviewQuestionOut(
                        id=int(qr["id"]),
                        item_id=int(qr["item_id"]),
                        item_title=str(qr["item_title"] or ""),
                        item_type=qr["item_type"],
                        item_url=str(qr["item_url"] or ""),
                        digest_date=str(qr["digest_date"] or ""),
                        interview_score=float(qr["interview_score"] or 0.0),
                        enrichment_mode=str(qr["enrichment_mode"] or "Deterministic"),
                        track=qr["track"],
                        level=qr["level"],
                        difficulty=qr["difficulty"],
                        question_type=qr["question_type"],
                        question=qr["question"],
                        answer_framework=json.loads(qr["answer_framework_json"] or "[]"),
                        follow_up=qr["follow_up"] or "",
                        topics=json.loads(qr["topics_json"] or "[]"),
                        score_source=qr["score_source"] or "heuristic",
                        next_review_at=qr["next_review_at"],
                        ease_factor=float(qr["ease_factor"]),
                        interval_days=int(qr["interval_days"]),
                        repetitions=int(qr["repetitions"]),
                        last_practiced_at=qr["last_practiced_at"],
                        is_due=True,
                    )
                )

        items = [_row_to_item_out(r, sources_map.get(int(r["id"]), [])) for r in rows]
        for it in items:
            it.questions = questions_map.get(it.id, [])
        return target_date, items, questions_map


def edition_archive_path(editions_dir: Path, digest_date: str, edition: str) -> Path:
    """Return data/editions/YYYY/MM/DD/{edition}.epub path."""
    parts = digest_date.split("-")
    if len(parts) == 3:
        return editions_dir / parts[0] / parts[1] / parts[2] / f"{edition}.epub"
    return editions_dir / digest_date / f"{edition}.epub"


async def generate_and_archive_edition(
    db: Database,
    settings: Settings,
    *,
    digest_date: str | None = None,
    edition: EditionKind = "full",
    persist: bool = True,
) -> tuple[str, bytes, Path]:
    """Build EPUB bytes for a digest date and optionally persist it in data/editions/."""
    target_date, items, questions_map = await load_edition_data(
        db, settings, digest_date=digest_date
    )
    raw_bytes = build_epub_bytes(
        digest_date=target_date,
        edition=edition,
        items=items,
        questions_by_item=questions_map,
    )
    out_path = edition_archive_path(settings.editions_dir, target_date, edition)
    if persist and edition != "bookmarked":
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(raw_bytes)
    return target_date, raw_bytes, out_path


async def archive_daily_editions(
    db: Database,
    settings: Settings,
    *,
    digest_date: str,
) -> list[Path]:
    """Generate and persist all 4 standard editions (full, news, papers, interview) for a date."""
    target_date, items, questions_map = await load_edition_data(
        db, settings, digest_date=digest_date
    )
    written: list[Path] = []
    for edition in ("full", "news", "papers", "interview"):
        raw_bytes = build_epub_bytes(
            digest_date=target_date,
            edition=edition,  # type: ignore[arg-type]
            items=items,
            questions_by_item=questions_map,
        )
        out_path = edition_archive_path(settings.editions_dir, target_date, edition)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(raw_bytes)
        written.append(out_path)
    return written
