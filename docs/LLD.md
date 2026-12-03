# Low-Level Design (LLD) — `ainews`

## Repository & Module Layout

```text
ainews/
├── .env.example                          # Configuration template
├── .github/workflows/
│   ├── ci.yml                            # Pytest + static/server Vite builds + Playwright E2E
│   └── daily-digest.yml                  # 07:00 IST cron -> refresh -> export-static -> Pages + gh-data
├── docs/                                 # HLD, LLD, API/CLI, and Usage documentation
├── backend/
│   ├── pyproject.toml                    # uv Python project & dependencies
│   ├── app/
│   │   ├── main.py                       # FastAPI lifespan, CORS, APScheduler, frontend/dist SPA mount
│   │   ├── config.py                     # Settings(BaseSettings), timezone & provider resolution
│   │   ├── schemas.py                    # Pydantic API & domain schemas
│   │   ├── scheduler.py                  # APScheduler CronTrigger registration
│   │   ├── cli.py                        # Headless CLI (`refresh`, `export-static`)
│   │   ├── api/
│   │   │   ├── routes.py                 # Core digest, sources, refresh lock, prefs, EPUB & OPDS endpoints
│   │   │   └── interview_routes.py       # Radar, questions, Daily Challenge, SM-2 practice & analytics
│   │   ├── db/
│   │   │   ├── migrations.py             # Ordered schema migrations creating 9 domain tables
│   │   │   └── database.py               # Async SQLite connection manager + BEGIN IMMEDIATE refresh lock
│   │   ├── ingestion/
│   │   │   ├── sources_registry.py       # 14 default sources across labs, news, HN, arXiv, HF, GitHub
│   │   │   ├── normalizer.py             # URL canonicalization, arXiv ID parsing, SHA-256 content_hash
│   │   │   ├── quality.py                # Boilerplate/paywall detection & content_quality_score
│   │   │   ├── fetchers.py               # Parallel httpx fetchers + trafilatura extraction
│   │   │   ├── dedup.py                  # Exact URL/arXiv merge & cross-headline story clustering
│   │   │   └── service.py                # Pipeline orchestrator, digest queries, archive dates
│   │   ├── enrichment/
│   │   │   ├── taxonomy.py               # 10 AI topics, 4 tracks, concept catalog, 5-dim heuristic rubric
│   │   │   ├── schemas.py                # Strict non-union JSON Schemas for LLM structured output
│   │   │   ├── deterministic.py          # Honest extractive fallback with insufficient-source guard
│   │   │   ├── llm_providers.py          # NvidiaNemotronProvider, Gemini, OpenAI, Anthropic + backoff
│   │   │   ├── pipeline.py               # Content-hash cache, concurrency/budget caps, enrichment_runs
│   │   │   └── interview_engine.py       # SM-2 scheduler, Daily Challenge, weak-topic analytics
│   │   └── export/
│   │       ├── epub_builder.py           # EPUB 3.0 builder + data/editions/YYYY/MM/DD/*.epub archiver
│   │       └── opds.py                   # OPDS 1.2 Atom XML feed generator (server & static modes)
│   └── tests/                            # 30 automated pytest tests across all 5 phases
└── frontend/
    ├── package.json & vite.config.ts     # React 19 + Tailwind v4 + VITE_BASE_PATH support
    ├── public/
    │   ├── manifest.webmanifest          # Relative-scope Android PWA manifest
    │   ├── sw.js                         # Versioned offline Service Worker (`ainews-cache-v1`)
    │   └── icons/                        # 192x192, 512x512, maskable PNG icons
    ├── src/
    │   ├── App.tsx                       # Root dashboard, filters, polling, modal orchestration
    │   ├── api/client.ts                 # Dual-mode (`server` | `static`) API adapter
    │   ├── api/localStore.ts             # On-device bookmarks, SM-2 progress & JSON backup/restore
    │   ├── types/digest.ts               # TypeScript interfaces matching FastAPI schemas
    │   └── components/                   # HeaderBar, MobileBottomNav, DailySnapshot, NewsCard, PaperCard,
    │                                     # InterviewPrepView, ReaderView, ItemDetailModal, SourcesModal
    └── tests/                            # Playwright config, test server launcher, desktop + Pixel 7 E2E
```

---

## Ingestion, Quality & Story Clustering Pipeline

```mermaid
flowchart LR
    A["Enabled Sources\n(SQLite sources table)"] --> B["Parallel Fetchers\n(asyncio.gather + retry)"]
    B --> C["Per-Source Health Update\n(last_success_at / consecutive_failures)"]
    B --> D["URL Canonicalization\n(strip utm_*, normalize arXiv ID)"]
    D --> E["Pre-Dedup Exact URLs\n(merge arXiv + HF + HN links)"]
    E --> F["Full-Text Extraction\n(trafilatura in thread pool)"]
    F --> G["Quality Assessment\n(paywall check + content_quality_score)"]
    G --> H["Cross-Outlet Clustering\n(title Jaccard + entity + body overlap)"]
    H --> I["SHA-256 content_hash\n& SQLite Persistence\n(items + item_sources)"]
```

- **Pre-deduplication (`pre_dedup_exact_urls` in `dedup.py`):** Collapses identical canonical URLs and matching `arxiv_id` values before article extraction, merging arXiv categories/PDF URLs with Hugging Face upvotes/code links and Hacker News discussion metrics.
- **Cross-Outlet Clustering (`cluster_and_deduplicate` in `dedup.py`):** Groups distinct URLs covering the same announcement via title token Jaccard (`>= 0.48`), OR shared AI entities (`OpenAI`, `NVIDIA`, `Nemotron`, `Claude`, etc.) combined with body token Jaccard (`>= 0.34`), OR high body overlap (`>= 0.48`).
- **Canonical Winner Selection:** Ranks `research` (`40`) > `lab_blog` (`35`) > `news` (`20`) > `community` (`15`) > `code` (`10`) plus `priority_hint` and body length. Secondary links are saved in `item_sources` (`primary`, `related_coverage`, `discussion`, `code_repo`) and `related_headlines`.

---

## NVIDIA Nemotron Enrichment & Deterministic Fallback

```mermaid
flowchart TD
    START["Pending Item + content_hash"] --> HC{"Existing enriched item\nwith same content_hash?"}
    HC -- Yes --> REUSE["Reuse Enrichment\n(status='cached', cache_hits += 1)"]
    HC -- No --> BUD{"Active LLM key &\nbudget remaining?"}
    BUD -- No --> DET["Deterministic Analyzer\n(score_source='heuristic')"]
    BUD -- Yes --> NIM["LLM Request\n(json_schema strict mode)"]
    NIM --> RES{"Response Status"}
    RES -- "400/422 Schema Rejected" --> JOBJ["Downgrade to\nresponse_format=json_object"]
    RES -- "429 / 503" --> BACK["Exponential Backoff + Jitter\n(rate_limit_errors += 1)"]
    RES -- "200 OK" --> PARSE["Strip reasoning / fences\n& Pydantic Validate"]
    JOBJ --> PARSE
    BACK --> NIM
    PARSE -- Valid --> SAVE["Persist LLM Output\n(status='enriched', score_source='llm')"]
    PARSE -- "Invalid JSON" --> RETRY{"Retry <= LLM_RETRY_LIMIT?"}
    RETRY -- Yes --> NIM
    RETRY -- No --> DET
    DET --> GUARD{"quality < 0.35 or\nextraction failed?"}
    GUARD -- Yes --> FLAG["Append notice:\n'Technical details are insufficient\nin the available source material.'"]
    GUARD -- No --> SAVE_FB["Persist Extractive Summary\n& Starter Q&As (status='fallback')"]
    FLAG --> SAVE_FB
```

- **Strict JSON Schema Design (`enrichment/schemas.py`):** Uses dedicated non-union Pydantic models (`NewsEnrichmentLLMOut`, `PaperEnrichmentLLMOut`, `RepoEnrichmentLLMOut`) with `additionalProperties: false` enforced recursively.
- **Provider Resolution (`config.py`):** When `LLM_PROVIDER=auto`, checks keys in order: `nvidia` (`NVIDIA_API_KEY`) -> `gemini` (`GEMINI_API_KEY`) -> `openai` (`OPENAI_API_KEY`) -> `anthropic` (`ANTHROPIC_API_KEY`) -> `deterministic`.

---

## Interview Prep Radar & SM-2 Spaced Repetition

1. **5-Dimension Weighted Rubric (`taxonomy.py`):**

   ```text
   interview_score =
       technical_depth         * 0.25 +
       industry_relevance      * 0.20 +
       interview_applicability * 0.25 +
       novelty                 * 0.15 +
       implementation_relevance* 0.15
   ```

   Every score tracks `score_source` (`llm` vs `heuristic`).

2. **Three Preparation Levels & Four Tracks:**
   - **Tracks:** `applied_ml` (Applied ML & GenAI), `system_design` (ML System Design & MLOps), `research` (AI Research & Foundations), `industry` (Product, Strategy & Industry).
   - **Levels:** `understand` (`Core`), `explain` (`Deep Dive`), `apply` (`Staff/Design`).

3. **SM-2 Spaced Repetition (`interview_engine.py` & `localStore.ts`):**
   - Confidence ratings `1–5` map to SM-2 quality `{1: 0, 2: 2, 3: 3, 4: 4, 5: 5}`.
   - Ratings `< 3` reset `repetitions = 0` and `interval_days = 1`.
   - Ratings `>= 3` schedule `1d -> 6d -> round(interval_days * ease_factor)` with `ease_factor = max(1.3, ease_factor + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)))`.
   - **Daily 5-Question Challenge:** Mixes up to 2 overdue spaced-repetition reviews with highest-signal unpracticed questions prioritized by track and item diversity.

---

## 9-Table SQLite Database Schema

```mermaid
erDiagram
    sources {
        int id PK
        text slug UK
        text source_type
        int enabled
        int consecutive_failures
    }
    items {
        int id PK
        text external_id UK
        text canonical_url UK
        text content_hash
        text duplicate_group_id
        text item_type
        text digest_date
        real content_quality_score
        real interview_score
        text enrichment_mode
    }
    item_sources {
        int id PK
        int item_id FK
        text url
        text relationship
    }
    digest_runs {
        int id PK
        text digest_date
        text status
        text lock_owner
        int items_enriched
    }
    enrichment_runs {
        int id PK
        int digest_run_id FK
        text provider
        text model
        int cache_hits
        int fallback_count
    }
    interview_questions {
        int id PK
        int item_id FK
        text track
        text level
        text difficulty
        real ease_factor
        int interval_days
        text next_review_at
    }
    practice_sessions {
        int id PK
        int question_id FK
        int confidence_rating
        text practiced_at
    }
    user_preferences {
        text key PK
        text value_json
    }
    reading_progress {
        text edition_key PK
        int item_id FK
        int chapter_index
        real scroll_pct
    }

    items ||--o{ item_sources : "consolidated coverage"
    items ||--o{ interview_questions : "generates"
    items ||--o{ reading_progress : "tracks"
    interview_questions ||--o{ practice_sessions : "logs SM-2"
    digest_runs ||--o{ enrichment_runs : "records telemetry"
```

- **Concurrency & Locking (`database.py`):** Enables `PRAGMA journal_mode=WAL;`, `PRAGMA foreign_keys=ON;`, and `PRAGMA busy_timeout=5000;`. `acquire_refresh_lock()` uses `BEGIN IMMEDIATE` to reject concurrent runs, and `Database.initialize()` marks stale `running` jobs `failed` on startup.

---

## EPUB 3.0 & OPDS 1.2 Packaging Specification

- **Archive Structure (`epub_builder.py`):**
  - `mimetype` (entry #0, `ZIP_STORED` uncompressed: `application/epub+zip`)
  - `META-INF/container.xml`
  - `OEBPS/package.opf` (EPUB 3.0 metadata + manifest + spine referencing `toc.ncx` for EPUB 2 compatibility)
  - `OEBPS/nav.xhtml` + `OEBPS/toc.ncx`
  - `OEBPS/styles.css`
  - `OEBPS/cover.xhtml` -> `news_*.xhtml` -> `paper_*.xhtml` -> `interview_*.xhtml` -> `glossary.xhtml` -> `references.xhtml`
- **Historical Archive Layout:** `data/editions/YYYY/MM/DD/{full,news,papers,interview}.epub`
- **OPDS 1.2 Feeds (`opds.py`):** Atom XML acquisition & archive navigation feeds served at `/api/opds` & `/api/opds/{date}` (server mode) or `api/opds.xml` & `api/opds/{date}.xml` (static mode).
