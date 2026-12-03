# `ainews` — Daily AI Intelligence, Research Papers & Interview Prep

*Understand the AI world. Explore groundbreaking research. Prepare for the interviews of tomorrow.*

`ainews` is an AI news & research analyst, technical interview prep system, installable Android PWA, and daily EPUB 3.0 / OPDS 1.2 digital magazine—powered by **NVIDIA Nemotron (NIM API)** with an automatic **deterministic fallback**.

---

## Features

- **AI World News:** Aggregates AI lab blogs, tech journalism, and Hacker News, extracts full text (`trafilatura`), clusters duplicate coverage across outlets, and summarizes key details.
- **Research & Code Radar:** Combines daily **arXiv** papers, **Hugging Face Daily Papers** (upvotes & code links), and trending **GitHub AI repositories** into structured breakdowns.
- **Interview Prep Radar:** Scores developments across a 5-dimension rubric, generates Level 1–3 questions (`Understand`, `Explain`, `Apply`) across 4 tracks, curates a **Daily 5-Question Challenge**, and tracks reviews with **SM-2 spaced repetition**.
- **Android PWA & `.epub` / OPDS Reader:** Installs on Android Chrome with offline caching, includes an **In-App Digest Reader**, exports valid **EPUB 3.0** editions (`full`, `news`, `papers`, `interview`), and exposes an **OPDS 1.2** feed for Moon+ Reader, KOReader, and ReadEra.
- **`$0` Free Deployment:** Runs locally on one FastAPI port or deploys free on **GitHub Actions + GitHub Pages** with daily `07:00 IST` refreshes.

---

## Quickstart

### Local Single-Server

```bash
# 1. Build frontend PWA
cd frontend && npm ci && npm run build

# 2. Configure & start backend (serves both API and frontend/dist)
cd ../backend && uv sync
cp ../.env.example .env   # Optional: add NVIDIA_API_KEY=nvapi-...
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` and click **Refresh** (or run `uv run python -m app.cli refresh`).

### `$0` Free Cloud Deploy (GitHub Pages)

1. Push as a public GitHub repo with `main` as default branch.
2. Add `NVIDIA_API_KEY` under **Settings -> Secrets and variables -> Actions** *(optional; runs in Deterministic mode if omitted)*.
3. Set **Settings -> Pages -> Source** to **GitHub Actions**.
4. Run **Actions -> Daily AI News & EPUB Deploy -> Run workflow** once.
5. Open `https://<your-username>.github.io/<your-repo>/` on Android Chrome to **Install App** or download `.epub` editions.

---

## Documentation (`docs/`)

| Document | Contents |
|---|---|
| **[High-Level Design (HLD)](docs/HLD.md)** | System architecture diagram, Dynamic Server vs `$0` Static Cloud modes, and tech stack |
| **[Low-Level Design (LLD)](docs/LLD.md)** | Module layout, ingestion/clustering pipeline, Nemotron + fallback flow, SM-2 & rubric math, 9-table SQLite ER schema, and EPUB 3.0 layout |
| **[API, CLI & Configuration](docs/API_AND_CLI.md)** | REST endpoints, static JSON exports, CLI commands, and `.env` reference |
| **[Usage, Android & Deploy Guide](docs/USAGE_AND_DEPLOY.md)** | Local dev, Android PWA install, `.epub`/OPDS e-reader setup, CI/CD, and troubleshooting |

---

## Tests

```bash
cd backend && uv run pytest -v
cd ../frontend && npm run build && npx playwright test
```
