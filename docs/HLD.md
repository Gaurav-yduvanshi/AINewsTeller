# High-Level Design (HLD) — `ainews`

*Understand the AI world. Explore groundbreaking research. Prepare for the interviews of tomorrow.*

`ainews` is designed as a single-codebase, dual-delivery system: it runs either as a **local/self-hosted dynamic FastAPI server** or as a **$0 static HTTPS PWA + EPUB/OPDS archive** built daily by GitHub Actions and served from GitHub Pages.

---

## System Architecture

```mermaid
flowchart TB
    subgraph Sources["External Data Sources (No Auth Required)"]
        RSS["AI Lab & Tech RSS\nOpenAI, DeepMind, HF, PyTorch, NVIDIA, TechCrunch, etc."]
        HN["Hacker News Algolia API"]
        ARXIV["arXiv Atom API\ncs.AI, cs.LG, cs.CL, cs.CV, stat.ML"]
        HFP["Hugging Face Daily Papers API"]
        GH["GitHub AI Repositories API"]
    end

    subgraph Core["Python Backend Engine (backend/app/)"]
        ING["Ingestion & Story Clustering\nfetchers -> normalizer -> quality -> dedup"]
        ENR["Enrichment Pipeline\nNVIDIA NIM Nemotron / Secondary LLMs / Deterministic"]
        IQ["Interview Engine\n5-Dim Rubric, Levels 1-3, SM-2, Daily Challenge"]
        EXP["Publishing Engine\nEPUB 3.0 Builder + OPDS 1.2 Generator"]
        DB[("SQLite (WAL + Foreign Keys)\n9 Domain Tables + Migrations")]
    end

    subgraph Delivery["Delivery Surfaces"]
        API["FastAPI REST + Static SPA Server\n(Local / Self-Hosted + APScheduler)"]
        CLI["Headless CLI + GitHub Actions\n(Daily 07:00 IST Cron + gh-data DB Cache)"]
        PAGES["GitHub Pages HTTPS CDN\n(Static JSON + EPUB Archive + OPDS XML)"]
    end

    subgraph Clients["User Devices"]
        WEB["Desktop & Mobile Browser"]
        PWA["Installable Android PWA\n(Offline SW + localStorage Study State)"]
        EREADER["Android E-Readers\n(KOReader, Moon+ Reader, ReadEra)"]
    end

    RSS & HN & ARXIV & HFP & GH --> ING
    ING --> ENR --> DB
    DB <--> IQ
    DB --> EXP
    DB <--> API
    CLI --> ING
    CLI --> EXP
    CLI --> PAGES
    API <--> WEB
    API <--> PWA
    PAGES --> PWA
    API --> EREADER
    PAGES --> EREADER
```

---

## Dual Operating Modes (Server vs `$0` Static Cloud)

| Dimension | Dynamic Server Mode (`VITE_API_MODE=server`) | `$0` GitHub Pages Mode (`VITE_API_MODE=static`) |
|---|---|---|
| **Hosting Cost** | `$0` (runs on your PC / local network / Tailscale) | `$0/month` (public GitHub repo + Actions + Pages) |
| **HTTPS for Android PWA** | Requires Tailscale Serve, Caddy, or `adb reverse` | Automatic HTTPS (`https://<user>.github.io/<repo>/`) |
| **Refresh Trigger** | On-demand `POST /api/refresh` button + `APScheduler` | Daily `07:00 IST` cron + manual GitHub `workflow_dispatch` |
| **SQLite Persistence** | Live local `data/ainews.db` | Cached across runs in orphan `gh-data` branch |
| **Bookmarks & SM-2 Progress** | Stored in SQLite (`items`, `practice_sessions`) | Stored on-device in browser `localStorage` + JSON Backup |
| **EPUB & OPDS** | Dynamic `/api/epub` & `/api/opds` | Pre-built `/editions/YYYY/MM/DD/*.epub` & `/api/opds.xml` |

---

## Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Backend Runtime** | Python 3.12+, `uv`, FastAPI, Uvicorn | Async API server, lifespan management, static SPA serving |
| **Persistence** | SQLite + `aiosqlite` (`WAL` mode, `FK=ON`) | Single-file relational store with ordered `schema_migrations` |
| **Ingestion** | `httpx`, `feedparser`, `trafilatura`, `beautifulsoup4` | Async fetching, RSS/Atom/XML/JSON parsing, article extraction |
| **Validation & Config** | Pydantic v2, `pydantic-settings` | Strict LLM JSON Schema models, API DTOs, `.env` settings |
| **AI Enrichment** | NVIDIA NIM (`Nemotron`), Gemini, OpenAI, Anthropic | Structured analysis with deterministic NLP fallback |
| **Scheduling & CLI** | `APScheduler`, `argparse` (`app.cli`) | Cron refreshes and static bundle export |
| **EPUB & OPDS** | Python stdlib `zipfile`, `xml.etree.ElementTree` | Zero-dependency EPUB 3.0 + OPDS 1.2 Atom generation |
| **Frontend & PWA** | React 19, TypeScript, Vite 6, Tailwind CSS v4, `lucide-react` | Responsive dashboard, offline SW (`sw.js`), In-App Reader |
| **Verification** | `pytest`, `pytest-asyncio`, `respx`, Playwright (`Chromium` & `Pixel 7`) | Mocked backend suite + desktop/mobile E2E browser tests |
