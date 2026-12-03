"""FastAPI application entrypoint for ainews."""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.interview_routes import interview_router
from app.api.routes import router as api_router
from app.config import get_settings
from app.db.database import get_db
from app.ingestion.sources_registry import seed_default_sources
from app.scheduler import create_scheduler


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    db = get_db()
    await db.initialize()
    async with db.connect() as conn:
        await seed_default_sources(conn)
    scheduler = create_scheduler(db, settings)
    if scheduler is not None:
        scheduler.start()
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)


app = FastAPI(
    title="ainews API",
    version="0.1.0",
    description="Personal AI Research Analyst, Technical Interview Prep Platform & Digital Magazine",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
app.include_router(interview_router)

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def _mount_frontend_if_built(fastapi_app: FastAPI) -> None:
    if not FRONTEND_DIST.exists():
        return
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        fastapi_app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")
    icons_dir = FRONTEND_DIST / "icons"
    if icons_dir.exists():
        fastapi_app.mount("/icons", StaticFiles(directory=str(icons_dir)), name="icons")

    @fastapi_app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(FRONTEND_DIST.resolve()):
            media_type = None
            if candidate.name == "manifest.webmanifest":
                media_type = "application/manifest+json"
            elif candidate.name == "sw.js":
                media_type = "application/javascript"
            return FileResponse(str(candidate), media_type=media_type)
        return FileResponse(str(FRONTEND_DIST / "index.html"))


_mount_frontend_if_built(app)
