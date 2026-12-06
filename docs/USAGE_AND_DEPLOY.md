# Usage, Android PWA, EPUB/OPDS & `$0` Deployment Guide

## 1. Local Single-Server Mode

Serve both the FastAPI API and the built React PWA on one port (`8000`):

```bash
cd frontend
npm ci
npm run build

cd ../backend
uv sync
cp ../.env.example .env
# Optional: add NVIDIA_API_KEY=nvapi-... in .env
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` and click **Refresh** in the top bar (or run `uv run python -m app.cli refresh`).

---

## 2. Local Development Mode (Hot Reload)

```bash
# Terminal 1 — FastAPI backend
cd backend && uv run uvicorn app.main:app --reload --port 8000

# Terminal 2 — Vite React dev server (proxies /api -> :8000)
cd frontend && npm run dev
```

Open `http://localhost:5173`.

---

## 3. `$0` Free Cloud Deployment (GitHub Actions + GitHub Pages)

Deploy `ainews` for **$0/month with automatic HTTPS, zero cold starts, daily 07:00 IST NVIDIA Nemotron refreshes, and persistent `.epub` / OPDS archives**:

1. Push this repository as a **public GitHub repository** and ensure `main` is your default branch (**Settings -> Branches**).
2. Add your NVIDIA NIM API key (`nvapi-...` from [build.nvidia.com](https://build.nvidia.com)) under **Settings -> Secrets and variables -> Actions -> New repository secret** as `NVIDIA_API_KEY` *(optional; runs in Deterministic mode without any key)*.
3. Under **Settings -> Pages -> Build and deployment -> Source**, select **GitHub Actions**.
4. Open the **Actions** tab, select **Daily AI News & EPUB Deploy**, and click **Run workflow**.
   - The workflow restores `data/ainews.db` from the orphan `gh-data` branch (initializing it on the first run), runs `app.cli refresh`, builds the static PWA, exports JSON/EPUB/OPDS, deploys to GitHub Pages, and saves `ainews.db` back to `gh-data`.
   - Your live app is available at `https://<your-username>.github.io/<your-repo>/`.

---

## 4. Installing & Using on an Android Smartphone

- **From GitHub Pages (Recommended):**
  1. Open `https://<your-username>.github.io/<your-repo>/` in **Android Chrome**.
  2. Tap **Install App** in the header (or Chrome `⋮` menu -> **Install app**).
  3. Previously loaded digests, full article briefings, and **Digest Reader** chapters remain available offline via `sw.js` (`ainews-cache-v1`).
  4. Use **Settings (gear icon) -> Export Backup (.json)** to export or restore your on-device bookmarks and SM-2 progress.
- **From a Local PC over USB or VPN:**
  - Android Chrome requires `https://` or `http://localhost` for standalone PWA installation and Service Workers. Use **Tailscale Serve**, **Caddy**, or USB **`adb reverse tcp:8000 tcp:8000`** (`http://localhost:8000` on phone).

---

## 5. Reading `.epub` Editions & Subscribing via OPDS

- **One-Tap `.epub` Download:** Tap **`.epub`** in the header or inside **Digest Reader** to download `ainews-YYYY-MM-DD-full.epub` (or section-specific `papers`, `interview`, `bookmarked` editions) and open it in **Moon+ Reader**, **ReadEra**, **KOReader**, **PocketBook**, or **Google Play Books**.
- **OPDS 1.2 Auto-Sync:** Copy your OPDS URL from **Settings (gear icon)**:
  - GitHub Pages: `https://<your-username>.github.io/<your-repo>/api/opds.xml`
  - Local Server: `http://<your-server-ip>:8000/api/opds`
  Add it inside **KOReader**, **Moon+ Reader Pro**, or **Librera** to browse and pull daily and archived `.epub` editions directly.

---

## 6. Using the Dashboard Sections

- **AI World News:** Read consolidated briefings with `+N sources` badges, click **Full briefing** to view all linked coverage in `item_sources`, or filter by topic/search.
- **Research & Code:** Review 4-part paper breakdowns (*Problem*, *Core Method*, *Key Results*, *Limitations*), open arXiv PDFs and official code repos, and monitor GitHub AI repositories.
- **Interview Radar:** Filter by track (`Applied ML`, `System Design`, `Research`, `Industry`), Level (`understand`, `explain`, `apply`), or `Due only`, or switch to **Daily 5-Question Challenge**. Click **Reveal Answer Framework** and rate recall (`1–5`) to schedule SM-2 reviews. Click any concept chip to search related stories.
- **Digest Reader:** Distraction-free chapter reader (`Paper`, `Sepia`, `E-Ink`, `Dark` themes; `Serif` / `Sans`; `S–XL` font sizes; chapter TOC drawer; persisted reading progress).

---

## 7. Testing, CI/CD & Troubleshooting

### Automated Tests

```bash
# Backend unit, ingestion, Nemotron, SM-2, EPUB 3.0, OPDS, and CLI tests (30 tests)
cd backend && uv run pytest -v

# Frontend TypeScript check + static & server production builds
cd ../frontend
VITE_API_MODE=static VITE_BASE_PATH=/ainews/ npm run build
npm run build

# End-to-end Playwright suite (Desktop Chrome + Pixel 7 mobile viewport)
npx playwright test
```

### GitHub Actions Workflows

- **[`.github/workflows/ci.yml`](../.github/workflows/ci.yml):** Runs `pytest`, builds static & server frontend bundles, and executes Playwright E2E tests.
- **[`.github/workflows/daily-digest.yml`](../.github/workflows/daily-digest.yml):** Scheduled daily at `06:47 IST` (`cron: "17 1 * * *"`, off-peak so the site is live by `07:00 IST`), triggers on `main` code pushes, and supports manual `workflow_dispatch`.

### Troubleshooting

- **"Install App" missing on Android Chrome over LAN HTTP:** Chrome requires `https://` or `http://localhost` for PWA installation and Service Workers. Use GitHub Pages HTTPS, Tailscale Serve, or `adb reverse tcp:8000 tcp:8000`.
- **App shows `Deterministic` with `NVIDIA_API_KEY` set:** Ensure `.env` is in `ainews/.env` or `ainews/backend/.env` (or named `NVIDIA_API_KEY` in GitHub Repository Secrets).
- **Rate limits (`429`) on NVIDIA NIM free tier:** `NvidiaNemotronProvider` applies exponential backoff with jitter, honors `MAX_LLM_REQUESTS_PER_REFRESH`, and falls back cleanly. Check `/api/enrichment/health` or the UI **Settings** modal.
- **Local Playwright Chromium path:** `frontend/playwright.config.ts` auto-detects cached Chromium in `~/.cache/ms-playwright` when `CI` is unset, or set `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH`.
