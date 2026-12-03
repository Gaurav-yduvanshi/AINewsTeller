# `ainews` — Your Daily AI Intelligence & Research Companion

*Understand the AI world. Explore groundbreaking research. Prepare for the interviews of tomorrow.*

## Overview

`ainews` is a local-first AI research analyst, technical interview preparation platform, and daily EPUB/OPDS digital magazine.

### Implementation Status
- [x] **Phase 1:** Backend core, 9-table SQLite schema + migrations, multi-source parallel ingestion, content hashing, story clustering, article quality assessment, and initial REST API.
- [x] **Phase 2:** NVIDIA Nemotron (`integrate.api.nvidia.com/v1`) JSON Schema structured enrichment, content-hash caching, budgets, and honest deterministic fallback.
- [x] **Phase 3:** Interview Prep Radar (5-dimension rubric, Level 1/2/3 questions, SM-2 spaced repetition, Daily Challenge).
- [x] **Phase 4:** React + TypeScript + Tailwind frontend, installable Android PWA, and offline In-App Digest Reader.
- [ ] **Phase 5:** EPUB 3.0 historical editions, OPDS 1.2 catalog, APScheduler daily refresh, and GitHub Pages `$0` free deployment pipeline.

## Quickstart (Phase 1 — Backend)

```bash
cd backend
uv sync
cp ../.env.example .env
uv run uvicorn app.main:app --reload --port 8000
```

## Running Automated Tests

```bash
cd backend
uv run pytest -v
```
