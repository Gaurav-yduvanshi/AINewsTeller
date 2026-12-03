# `ainews` — Your Daily AI Intelligence & Research Companion

*Understand the AI world. Explore groundbreaking research. Prepare for the interviews of tomorrow.*

## Overview

`ainews` is a full-stack AI research analyst, technical interview preparation platform, installable Android PWA, and daily EPUB 3.0 / OPDS 1.2 digital magazine.

### Implementation Status
- [x] **Phase 1:** Backend core, 9-table SQLite schema + migrations, multi-source parallel ingestion, content hashing, story clustering, article quality assessment, and initial REST API.
- [x] **Phase 2:** NVIDIA Nemotron (`integrate.api.nvidia.com/v1`) JSON Schema structured enrichment, content-hash caching, budgets, and honest deterministic fallback.
- [x] **Phase 3:** Interview Prep Radar (5-dimension rubric, Level 1/2/3 questions, SM-2 spaced repetition, Daily Challenge).
- [x] **Phase 4:** React + TypeScript + Tailwind frontend, installable Android PWA, and offline In-App Digest Reader.
- [x] **Phase 5:** EPUB 3.0 historical editions, OPDS 1.2 catalog, APScheduler daily refresh, and GitHub Pages `$0` free deployment pipeline.

---

## Local Single-Server Quickstart

```bash
# 1. Build frontend PWA bundle
cd frontend
npm ci
npm run build

# 2. Configure & start FastAPI backend (serves both API and frontend/dist)
cd ../backend
uv sync
cp ../.env.example .env
# Optional: add NVIDIA_API_KEY=nvapi-... in .env (works in Deterministic mode without any key)
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` and click **Refresh** (or run `uv run python -m app.cli refresh`).

---

## `$0` Free Cloud Deployment (GitHub Actions + GitHub Pages)

Deploy `ainews` for **$0/month with automatic HTTPS, zero cold starts, daily NVIDIA Nemotron refreshes at 07:00 IST, and persistent `.epub` / OPDS hosting**:

1. Push this repository as a **public GitHub repository** (ensure `main` is your default branch under **Settings -> Branches**).
2. Add your NVIDIA NIM key (`nvapi-...` from [build.nvidia.com](https://build.nvidia.com)) under **Settings -> Secrets and variables -> Actions -> New repository secret** as `NVIDIA_API_KEY`.
3. Enable GitHub Pages under **Settings -> Pages -> Build and deployment -> Source: `GitHub Actions`**.
4. Open the **Actions** tab, select **Daily AI News & EPUB Deploy**, and click **Run workflow**.
5. Once deployed, open `https://<your-username>.github.io/<your-repo>/` on your **Android smartphone in Chrome**:
   - Tap **Install App** (or Chrome menu -> **Add to Home Screen** / **Install app**) to install the offline-capable Android PWA.
   - Tap **`.epub`** in the header or inside the **Digest Reader** to download today's `.epub` edition for Moon+ Reader, ReadEra, KOReader, or Google Play Books.
   - Or add `https://<your-username>.github.io/<your-repo>/api/opds.xml` as an **OPDS catalog** inside KOReader / Moon+ Reader / Librera.

> **Note on Android PWA local hosting:** Android Chrome requires `https://` (automatically provided by GitHub Pages, or via Tailscale Serve / Caddy if self-hosting) or `http://localhost` (`adb reverse tcp:8000 tcp:8000`) for standalone PWA installation and Service Worker caching.

---

## Running Automated Tests

```bash
# Backend unit, ingestion, Nemotron, SM-2, EPUB 3.0, OPDS, and CLI tests
cd backend && uv run pytest -v

# Frontend build + Playwright Chromium (Desktop + Pixel 7 Android) E2E tests
cd ../frontend && npm run build && npx playwright test
```
