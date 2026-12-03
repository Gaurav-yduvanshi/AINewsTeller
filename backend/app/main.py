"""FastAPI application entrypoint for ainews."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.interview_routes import interview_router
from app.api.routes import router as api_router
from app.db.database import get_db
from app.ingestion.sources_registry import seed_default_sources


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db = get_db()
    await db.initialize()
    async with db.connect() as conn:
        await seed_default_sources(conn)
    yield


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
