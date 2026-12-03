"""Tests for Phase 5: EPUB 3.0 structure, historical archiving, OPDS 1.2, APScheduler, and CLI static export."""

import asyncio
import io
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

from fastapi.testclient import TestClient
import pytest

from app.cli import export_static_site
from app.config import Settings, get_settings
from app.db.database import Database
from app.export.epub_builder import archive_daily_editions, build_epub_bytes, load_edition_data
from app.main import app
from app.scheduler import create_scheduler


async def _seed_phase5_data(db: Database) -> None:
    async with db.connect() as conn:
        await conn.execute(
            """
            INSERT INTO items (
                external_id, canonical_url, content_hash, duplicate_group_id,
                item_type, title, url, source_slug, source_name, authors,
                published_at, fetched_at, digest_date, summary_short,
                summary_detailed_json, topics_json, metadata_json,
                importance_score, interview_score, score_source, rubric_json,
                interview_tracks_json, enrichment_mode, enrichment_status
            ) VALUES
            (
                'p5-news', 'https://example.com/news-amp', 'h5n', 'g5n',
                'news', 'OpenAI & NVIDIA Expand KV-Cache Inference \x0b\x0c <v2>',
                'https://example.com/news-amp', 'openai-blog', 'OpenAI News', '',
                '2026-12-03T01:00:00Z', '2026-12-03T02:00:00Z', '2026-12-03',
                'Low-latency serving & paged KV caching.',
                '{"what_happened": "OpenAI & NVIDIA released an inference update.", "technical_details": ["Paged KV Cache", "FP8 quantization"], "why_it_matters": "Cuts latency."}',
                '["Inference & Serving"]',
                '{"interview_brief": {"why_interviewers_care": "KV cache sizing is tested frequently.", "key_concepts": ["KV Cache", "FP8 Quantization"], "system_design_angle": "Memory bandwidth vs compute."}}',
                9.0, 8.6, 'llm',
                '{"technical_depth": 8.5, "industry_relevance": 9.0, "interview_applicability": 9.0, "novelty": 8.0, "implementation_relevance": 8.5}',
                '["system_design", "applied_ml"]', 'NVIDIA Nemotron', 'enriched'
            ),
            (
                'p5-paper', 'https://arxiv.org/abs/2612.00888', 'h5p', 'g5p',
                'paper', 'Hybrid RAG Retrieval Paper',
                'https://arxiv.org/abs/2612.00888', 'arxiv-ai', 'arXiv', 'Alice Smith',
                '2026-12-03T00:00:00Z', '2026-12-03T02:00:00Z', '2026-12-03',
                'Hybrid BM25 + dense vector retrieval.',
                '{"problem_statement": "Dense search misses exact symbols.", "core_method": "BM25 + pgvector + cross-encoder.", "key_results": ["+5.8% NDCG@10"], "limitations_and_takeaway": "8ms rerank cost."}',
                '["RAG"]',
                '{"arxiv_id": "2612.00888", "pdf_url": "https://arxiv.org/pdf/2612.00888.pdf", "interview_brief": {"why_interviewers_care": "Core production RAG pattern.", "key_concepts": ["Hybrid Search", "pgvector"], "system_design_angle": "Two-stage retrieval."}}',
                8.4, 8.2, 'llm',
                '{"technical_depth": 8.0, "industry_relevance": 8.0, "interview_applicability": 9.0, "novelty": 8.0, "implementation_relevance": 8.0}',
                '["applied_ml"]', 'NVIDIA Nemotron', 'enriched'
            )
            """
        )
        cur = await conn.execute("SELECT id, external_id FROM items")
        ids = {r["external_id"]: int(r["id"]) for r in await cur.fetchall()}
        await conn.execute(
            """
            INSERT INTO item_sources (item_id, source_slug, source_name, url, title, relationship, discovered_at)
            VALUES (?, 'techcrunch-ai', 'TechCrunch AI', 'https://techcrunch.com/kv', 'Coverage', 'related_coverage', '2026-12-03T02:00:00Z')
            """,
            (ids["p5-news"],),
        )
        await conn.execute(
            """
            INSERT INTO interview_questions (
                item_id, track, level, difficulty, question_type,
                question, answer_framework_json, follow_up, topics_json, score_source
            ) VALUES (?, 'system_design', 'apply', 'Staff/Design', 'system_design',
                      'How do you size GPU VRAM for KV cache?', '["2 * layers * heads * head_dim * seq_len * batch"]',
                      'How does GQA reduce it?', '["Inference & Serving"]', 'llm')
            """,
            (ids["p5-news"],),
        )
        await conn.commit()


async def test_epub_3_structure_xml_glossary_and_references(
    test_db: Database, test_settings: Settings
) -> None:
    await _seed_phase5_data(test_db)
    target_date, items, q_map = await load_edition_data(test_db, test_settings, digest_date="2026-12-03")
    items[0].title = items[0].title + "\x00"
    raw = build_epub_bytes(
        digest_date=target_date,
        edition="full",
        items=items,
        questions_by_item=q_map,
    )

    with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
        names = zf.namelist()
        assert names[0] == "mimetype"
        assert zf.getinfo("mimetype").compress_type == zipfile.ZIP_STORED
        assert zf.read("mimetype") == b"application/epub+zip"

        required = {
            "META-INF/container.xml",
            "OEBPS/package.opf",
            "OEBPS/nav.xhtml",
            "OEBPS/toc.ncx",
            "OEBPS/styles.css",
            "OEBPS/cover.xhtml",
            "OEBPS/glossary.xhtml",
            "OEBPS/references.xhtml",
        }
        assert required.issubset(set(names))

        # Every XML/XHTML document inside the EPUB must be strictly well-formed XML
        for name in names:
            if name.endswith((".xml", ".opf", ".ncx", ".xhtml")):
                ET.fromstring(zf.read(name).decode("utf-8"))

        glossary_text = zf.read("OEBPS/glossary.xhtml").decode("utf-8")
        assert "KV Cache" in glossary_text
        assert "pgvector" in glossary_text

        refs_text = zf.read("OEBPS/references.xhtml").decode("utf-8")
        assert "https://techcrunch.com/kv" in refs_text


async def test_archive_daily_editions_creates_all_four_files(
    test_db: Database, test_settings: Settings
) -> None:
    await _seed_phase5_data(test_db)
    written = await archive_daily_editions(test_db, test_settings, digest_date="2026-12-03")
    assert len(written) == 4
    for p in written:
        assert p.is_file()
        assert p.stat().st_size > 500
    assert (test_settings.editions_dir / "2026" / "12" / "03" / "full.epub").is_file()
    assert (test_settings.editions_dir / "2026" / "12" / "03" / "interview.epub").is_file()


def test_epub_and_opds_api_endpoints(test_settings: Settings) -> None:
    with TestClient(app) as client:
        from app.db.database import get_db

        asyncio.run(_seed_phase5_data(get_db()))

        epub_res = client.get("/api/epub?date=2026-12-03&edition=full")
        assert epub_res.status_code == 200
        assert epub_res.headers["content-type"].startswith("application/epub+zip")
        assert "ainews-2026-12-03-full.epub" in epub_res.headers["content-disposition"]
        with zipfile.ZipFile(io.BytesIO(epub_res.content), "r") as zf:
            assert zf.namelist()[0] == "mimetype"

        opds_res = client.get("/api/opds")
        assert opds_res.status_code == 200
        assert "application/atom+xml" in opds_res.headers["content-type"]
        root = ET.fromstring(opds_res.text)
        assert root.tag.endswith("feed")
        hrefs = [el.attrib.get("href", "") for el in root.iter() if el.tag.endswith("link")]
        assert "/api/epub?date=2026-12-03&edition=full" in hrefs

        opds_date = client.get("/api/opds/2026-12-03")
        assert opds_date.status_code == 200
        ET.fromstring(opds_date.text)


def test_scheduler_registers_when_cron_hour_set(
    test_db: Database, test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert create_scheduler(test_db, test_settings) is None

    monkeypatch.setenv("AUTO_REFRESH_CRON_HOUR", "7")
    get_settings.cache_clear()
    cfg = get_settings()
    sched = create_scheduler(test_db, cfg)
    assert sched is not None
    job = sched.get_job("daily_ainews_refresh")
    assert job is not None
    assert str(cfg.tz) == "Asia/Kolkata"


async def test_cli_export_static_bundle(
    test_db: Database, test_settings: Settings, tmp_path: Path
) -> None:
    await _seed_phase5_data(test_db)
    out_dir = tmp_path / "dist-site"
    summary = await export_static_site(
        out_dir=out_dir,
        base_url="https://example.github.io/ainews/",
        retention_days=90,
        settings=test_settings,
    )
    assert summary["digests"] == 1
    assert summary["epubs"] == 4
    assert summary["questions"] == 1

    assert (out_dir / "api" / "health.json").is_file()
    assert (out_dir / "api" / "archive" / "dates.json").is_file()
    assert (out_dir / "api" / "digest" / "latest.json").is_file()
    assert (out_dir / "api" / "digest" / "2026-12-03.json").is_file()
    assert (out_dir / "api" / "interview" / "challenge.json").is_file()
    assert (out_dir / "api" / "interview" / "questions.json").is_file()
    assert (out_dir / "editions" / "2026" / "12" / "03" / "full.epub").is_file()

    opds_xml = (out_dir / "api" / "opds.xml").read_text(encoding="utf-8")
    ET.fromstring(opds_xml)
    assert "https://example.github.io/ainews/editions/2026/12/03/full.epub" in opds_xml
