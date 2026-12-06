# API, CLI & Configuration Reference — `ainews`

## REST API & Static Export Contract

| Method & Endpoint | Static Export Counterpart | Purpose |
|---|---|---|
| `GET /api/health` | `api/health.json` | DB status, timezone, active provider/model, latest run, `enrichment_health` |
| `GET /api/enrichment/health` | Included in `api/health.json` | Aggregated LLM success rate, latency, rate limits, JSON errors, cache hits |
| `GET /api/digest` | `api/digest/{latest\|YYYY-MM-DD}.json` | Consolidated items (`date`, `section`, `track`, `topic`, `q`, `bookmarked`) + counts |
| `GET /api/archive/dates` | `api/archive/dates.json` | Available edition dates with section item counts |
| `GET /api/items/{item_id}` | Embedded in `digest/*.json` | Full item details, `related_sources`, and nested `questions` |
| `PATCH /api/items/{item_id}` | `localStore.ts` (`localStorage`) | Toggle `is_bookmarked` / `is_read` |
| `POST /api/refresh` | GitHub Actions `daily-digest.yml` | Acquire refresh lock & run ingestion + enrichment + EPUB archive (`sync`, `force_reenrich`) |
| `GET /api/runs/latest`, `GET /api/runs/{id}` | Included in `api/health.json` | Poll background refresh progress & errors |
| `GET /api/sources`, `PATCH /api/sources/{id}` | — | Inspect source failures & toggle feed sources on/off |
| `GET /api/interview/radar` | Derived from `digest/*.json` | Interview-ranked items with 5-dim rubric & Level 1–3 questions |
| `GET /api/interview/questions` | `api/interview/questions.json` | Filter flashcards by `track`, `level`, `difficulty`, `topic`, `date`, `due_only` |
| `GET /api/interview/challenge` | `api/interview/challenge.json` | 5 curated daily challenge questions |
| `POST /api/interview/questions/{id}/practice` | `localStore.ts` (`computeClientSm2`) | Submit `confidence_rating` (`1–5`) & `notes` to advance SM-2 schedule |
| `GET /api/interview/analytics` | Computed in `client.ts` | Streak days, due reviews, track mastery, weak topics |
| `GET/PUT /api/preferences`, `GET/PUT /api/reading-progress` | `localStore.ts` | Persist reader theme/font/size and chapter progress |
| `GET /api/epub` | `editions/YYYY/MM/DD/{edition}.epub` | Download EPUB 3.0 (`full`, `news`, `papers`, `interview`, `bookmarked`) |
| `GET /api/opds`, `GET /api/opds/{date}` | `api/opds.xml`, `api/opds/{date}.xml` | OPDS 1.2 Atom XML catalog for Android e-readers |

---

## Headless CLI (`backend/app/cli.py`)

```bash
cd backend

# Run ingestion, Nemotron/deterministic enrichment, and archive today's 4 .epub editions
uv run python -m app.cli refresh

# Force re-enrichment or override the digest date
uv run python -m app.cli refresh --force-reenrich --date 2026-12-03

# Export complete static bundle (JSON APIs, OPDS XML, and retained .epub editions)
uv run python -m app.cli export-static \
  --out ../frontend/dist \
  --base-url https://<your-username>.github.io/<your-repo>/ \
  --retention-days 90
```

---

## Environment Configuration Reference

Copy [`.env.example`](../.env.example) to `.env` (or `backend/.env`):

| Variable | Default | Description |
|---|---|---|
| `AINEWS_DB_PATH` | `./data/ainews.db` | SQLite database file path |
| `EDITIONS_DIR` | `./data/editions` | Root folder for `YYYY/MM/DD/*.epub` archives |
| `TIMEZONE` | `Asia/Kolkata` | IANA timezone for `digest_date`, streaks, and `APScheduler` |
| `LLM_PROVIDER` | `auto` | `auto`, `nvidia`, `gemini`, `openai`, `anthropic`, or `deterministic` |
| `NVIDIA_API_KEY` | *(empty)* | NVIDIA NIM API key (`nvapi-...`) |
| `NVIDIA_BASE_URL` | `https://integrate.api.nvidia.com/v1` | NVIDIA NIM OpenAI-compatible base URL |
| `NVIDIA_MODEL` | `nvidia/nemotron-3.5-lightning-30b-a3b` | NIM Nemotron model slug |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | *(empty)* / `gemini-2.5-flash` | Optional Google Gemini credentials |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | *(empty)* / `gpt-4o-mini` | Optional OpenAI credentials |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL` | *(empty)* / `claude-3-5-haiku-latest` | Optional Anthropic credentials |
| `MAX_LLM_REQUESTS_PER_REFRESH` | `50` | Max LLM calls per refresh before remaining items use deterministic fallback |
| `MAX_CONTENT_CHARS` | `12000` | Max extracted article characters sent to enrichment |
| `LLM_CONCURRENCY` | `3` | Max concurrent LLM requests (`asyncio.Semaphore`) |
| `LLM_RETRY_LIMIT` | `1` | Retries on invalid JSON / Pydantic schema mismatch |
| `LLM_TIMEOUT_SECONDS` | `90` | HTTP timeout per LLM request |
| `MAX_ARTICLES_PER_SOURCE` | `15` | Cap per RSS/HN feed |
| `MAX_ARXIV_PAPERS` | `25` | Cap for arXiv and HF Daily Papers |
| `MAX_GITHUB_REPOS` | `10` | Cap for GitHub AI repositories |
| `FETCH_TIMEOUT_SECONDS` | `20` | Per-source HTTP fetch timeout |
| `EXTRACT_FULL_TEXT` | `true` | Enable `trafilatura` article extraction |
| `AUTO_REFRESH_CRON_HOUR` | `7` (in `.env.example`) | Daily `0–23` hour in `TIMEZONE` to enable `APScheduler` (empty disables) |
