<div align="center">

# `ainews` (`AINewsTeller`)

**Personal AI Research Analyst, Technical Interview Prep System & Daily EPUB Magazine**

*Understand the AI world. Explore groundbreaking research. Prepare for the interviews of tomorrow.*

[![Live App](https://img.shields.io/badge/Live_PWA-GitHub_Pages-10b981?style=for-the-badge&logo=googlechrome&logoColor=white)](https://gaurav-yduvanshi.github.io/AINewsTeller/)
[![CI](https://github.com/Gaurav-yduvanshi/AINewsTeller/actions/workflows/ci.yml/badge.svg)](https://github.com/Gaurav-yduvanshi/AINewsTeller/actions/workflows/ci.yml)
[![Daily Deploy](https://github.com/Gaurav-yduvanshi/AINewsTeller/actions/workflows/daily-digest.yml/badge.svg)](https://github.com/Gaurav-yduvanshi/AINewsTeller/actions/workflows/daily-digest.yml)

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React_19-TypeScript-61DAFB?logo=react&logoColor=black)
![NVIDIA NIM](https://img.shields.io/badge/NVIDIA-Nemotron_NIM-76B900?logo=nvidia&logoColor=white)
![EPUB 3.0](https://img.shields.io/badge/EPUB_3.0-OPDS_1.2-f59e0b?logo=bookstack&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL_%2B_9_Tables-003B57?logo=sqlite&logoColor=white)

[Live Demo](https://gaurav-yduvanshi.github.io/AINewsTeller/) · [Features](#what-it-does) · [Architecture](#architecture-at-a-glance) · [Quickstart](#quickstart) · [Android & EPUB](#android-pwa--epub--opds) · [Documentation](#documentation-docs) · [Tests](#tests)

</div>

---

## Live Deployment

Try the live hosted edition updated daily at **07:00 IST** via GitHub Actions:

| Resource | Live Link |
|---|---|
| **Web Dashboard & Android PWA** | **[https://gaurav-yduvanshi.github.io/AINewsTeller/](https://gaurav-yduvanshi.github.io/AINewsTeller/)** |
| **OPDS 1.2 Catalog (E-Readers)** | `https://gaurav-yduvanshi.github.io/AINewsTeller/api/opds.xml` |
| **Daily Pipeline & `.epub` Builds** | **[GitHub Actions — Daily AI News & EPUB Deploy](https://github.com/Gaurav-yduvanshi/AINewsTeller/actions/workflows/daily-digest.yml)** |

> **Tip:** Open the live URL in **Android Chrome** and tap **Install App** for offline reading, or tap **`.epub`** in the header to download today's edition for Moon+ Reader, KOReader, or ReadEra.

---

## What It Does

Most AI trackers stop at headlines. **`ainews`** ingests daily AI news, research papers, and open-source repositories, consolidates duplicate coverage across outlets, synthesizes structured technical briefings with **NVIDIA Nemotron** (with an honest deterministic fallback), and converts every development into interview-ready flashcards and portable `.epub` editions.

| Pillar | Highlights |
|---|---|
| **AI World News** | Parallel RSS & HN Algolia ingestion across AI labs (`OpenAI`, `DeepMind`, `Hugging Face`, `PyTorch`, `NVIDIA`, `Simon Willison`) and tech press, `trafilatura` full-text extraction, prose cleaning (no table/CLI noise), and cross-outlet story clustering (`item_sources`). |
| **Research & Code Radar** | Merges **arXiv** (`cs.AI`, `cs.LG`, `cs.CL`, `cs.CV`, `stat.ML`) with **Hugging Face Daily Papers** (upvotes + official code repos) and **GitHub AI Repositories** into 4-part breakdowns (*Problem*, *Core Method*, *Key Results*, *Limitations*). |
| **Interview Prep Radar** | 5-dimension weighted rubric, 4 interview tracks (`Applied ML`, `System Design`, `Research`, `Industry`), Level 1–3 questions (`Understand` / `Explain` / `Apply`), **Daily 5-Question Challenge**, **SM-2 spaced repetition**, and weak-topic analytics. |
| **Android PWA & `.epub` / OPDS** | Installable offline-capable **Android PWA** (`sw.js`), **In-App Digest Reader** (`Paper`, `Sepia`, `E-Ink`, `Dark` themes), pure-Python **EPUB 3.0** daily archives (`full`, `news`, `papers`, `interview`), and **OPDS 1.2** feeds for e-readers. |
| **Nemotron + Honest Fallback** | `NvidiaNemotronProvider` (`json_schema` strict mode, content-hash caching, budgets, exponential backoff) plus deterministic extractive summaries that explicitly flag sparse sources instead of inventing claims. |

---

## Architecture at a Glance

```mermaid
flowchart LR
    S["Sources\nRSS · HN · arXiv\nHF Papers · GitHub"] --> ING["Ingestion & Clustering\ntrafilatura · quality\ncontent_hash · dedup"]
    ING --> ENR["Enrichment\nNVIDIA Nemotron NIM\nor Deterministic Fallback"]
    ENR --> DB[("SQLite (WAL)\n9 Tables + SM-2")]
    DB --> SRV["FastAPI Server\nREST + APScheduler\nDynamic Mode"]
    DB --> GHA["GitHub Actions CLI\n07:00 IST Cron\nStatic Export + gh-data"]
    SRV & GHA --> PWA["Android PWA\nOffline SW +\nDigest Reader"]
    SRV & GHA --> EPUB["EPUB 3.0 & OPDS 1.2\nKOReader · Moon+ · ReadEra"]
```

> Deep-dive diagrams, module tree, SM-2 formulas, and the 9-table ER schema live in **[docs/HLD.md](docs/HLD.md)** and **[docs/LLD.md](docs/LLD.md)**.

---

## Quickstart

### Option 1: Local Single-Server (API + Built PWA on Port `8000`)

```bash
# 1. Build frontend PWA bundle
cd frontend && npm ci && npm run build

# 2. Install backend dependencies & configure optional API key
cd ../backend && uv sync
cp ../.env.example .env   # Optional: add NVIDIA_API_KEY=nvapi-... (works without a key in Deterministic mode)

# 3. Start FastAPI (serves API + frontend/dist + /api/epub + /api/opds)
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open **`http://localhost:8000`** and click **Refresh** (or run `uv run python -m app.cli refresh`).

<details>
<summary><strong>Option 2: Local Hot-Reload Dev Mode (FastAPI :8000 + Vite :5173)</strong></summary>

```bash
# Terminal 1 — Backend API
cd backend && uv run uvicorn app.main:app --reload --port 8000

# Terminal 2 — Frontend Vite dev server (proxies /api -> :8000)
cd frontend && npm run dev
```

Open **`http://localhost:5173`**.

</details>

<details>
<summary><strong>Option 3: $0 Free Cloud Deploy (GitHub Actions + GitHub Pages)</strong></summary>

Deploy for **$0/month** with automatic HTTPS, daily `07:00 IST` refreshes, persistent `gh-data` SQLite caching, and hosted `.epub` / OPDS archives:

1. Ensure the repository is **public** with `main` as default branch (**Settings -> Branches**).
2. Add your NVIDIA NIM key (`nvapi-...` from [build.nvidia.com](https://build.nvidia.com)) under **Settings -> Secrets and variables -> Actions** as `NVIDIA_API_KEY` *(optional; runs in Deterministic mode if omitted)*.
3. Set **Settings -> Pages -> Build and deployment -> Source** to **GitHub Actions**.
4. Run **Actions -> Daily AI News & EPUB Deploy -> Run workflow** once.
5. Open **`https://gaurav-yduvanshi.github.io/AINewsTeller/`**.

</details>

---

## Android PWA, `.epub` & OPDS

- **Install on Android:** Open **`https://gaurav-yduvanshi.github.io/AINewsTeller/`** in **Android Chrome** and tap **Install App** (or `⋮` -> **Install app**). Loaded digests, full briefings, and the **Digest Reader** work offline via `sw.js`; use **Settings -> Export Backup (.json)** to back up on-device bookmarks & SM-2 progress.
- **Download `.epub` Editions:** Tap **`.epub`** in the header or **Digest Reader** to open `ainews-YYYY-MM-DD-full.epub` (or section editions) in **Moon+ Reader**, **ReadEra**, **KOReader**, or **Google Play Books**.
- **Subscribe via OPDS 1.2:** Add **`https://gaurav-yduvanshi.github.io/AINewsTeller/api/opds.xml`** (or `http://<server-ip>:8000/api/opds` locally) as an OPDS catalog in **KOReader**, **Moon+ Reader Pro**, or **Librera**.

---

## Documentation (`docs/`)

| Guide | What You'll Find |
|---|---|
| **[High-Level Design (HLD)](docs/HLD.md)** | System architecture, Dynamic Server vs `$0` Static Cloud comparison, and tech stack |
| **[Low-Level Design (LLD)](docs/LLD.md)** | Module layout, ingestion/clustering pipeline, Nemotron + fallback flow, SM-2 & rubric math, 9-table ER diagram, EPUB 3.0 spec |
| **[API, CLI & Configuration](docs/API_AND_CLI.md)** | All REST endpoints, static JSON exports, `app.cli` commands, and `.env` reference table |
| **[Usage, Android & Deploy Guide](docs/USAGE_AND_DEPLOY.md)** | Local dev, `$0` GitHub Pages setup, Android PWA/OPDS guides, CI/CD, and troubleshooting |

---

## Tests

```bash
# Backend unit, ingestion, Nemotron, SM-2, EPUB 3.0, OPDS & CLI tests (32 tests)
cd backend && uv run pytest -v

# Frontend TypeScript check, static & server builds, and Playwright E2E (Desktop + Pixel 7)
cd ../frontend && VITE_API_MODE=static VITE_BASE_PATH=/AINewsTeller/ npm run build && npm run build && npx playwright test
```
