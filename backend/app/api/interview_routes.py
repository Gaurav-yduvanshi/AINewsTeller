"""Interview Prep Radar & Spaced Repetition API routes."""

from fastapi import APIRouter, HTTPException, Query

from app.config import get_settings
from app.db.database import get_db
from app.enrichment.interview_engine import (
    get_daily_challenge,
    get_interview_analytics,
    get_interview_radar,
    list_interview_questions,
    record_practice_session,
)
from app.schemas import (
    DailyChallengeResponse,
    InterviewAnalyticsOut,
    InterviewQuestionOut,
    InterviewRadarResponse,
    PracticeSessionIn,
    PracticeSessionOut,
)

interview_router = APIRouter(prefix="/api/interview", tags=["interview"])


@interview_router.get("/radar", response_model=InterviewRadarResponse)
async def interview_radar(
    date: str | None = Query(default=None),
    track: str | None = Query(default=None, pattern="^(applied_ml|system_design|research|industry)$"),
    topic: str | None = Query(default=None),
    min_score: float = Query(default=0.0, ge=0.0, le=10.0),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> InterviewRadarResponse:
    return await get_interview_radar(
        get_db(),
        date=date,
        track=track,
        topic=topic,
        min_score=min_score,
        q=q,
        limit=limit,
        offset=offset,
    )


@interview_router.get("/questions", response_model=list[InterviewQuestionOut])
async def get_questions(
    track: str | None = Query(default=None, pattern="^(applied_ml|system_design|research|industry)$"),
    level: str | None = Query(default=None, pattern="^(understand|explain|apply)$"),
    difficulty: str | None = Query(default=None, pattern="^(Core|Deep Dive|Staff/Design)$"),
    question_type: str | None = Query(default=None),
    topic: str | None = Query(default=None),
    date: str | None = Query(default=None),
    due_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=250),
    offset: int = Query(default=0, ge=0),
) -> list[InterviewQuestionOut]:
    return await list_interview_questions(
        get_db(),
        track=track,
        level=level,
        difficulty=difficulty,
        question_type=question_type,
        topic=topic,
        date=date,
        due_only=due_only,
        limit=limit,
        offset=offset,
    )


@interview_router.get("/challenge", response_model=DailyChallengeResponse)
async def daily_challenge(
    date: str | None = Query(default=None),
    size: int = Query(default=5, ge=1, le=15),
) -> DailyChallengeResponse:
    return await get_daily_challenge(get_db(), get_settings(), date=date, size=size)


@interview_router.post("/questions/{question_id}/practice", response_model=PracticeSessionOut)
async def practice_question(
    question_id: int,
    payload: PracticeSessionIn,
) -> PracticeSessionOut:
    session = await record_practice_session(
        get_db(),
        question_id,
        confidence_rating=payload.confidence_rating,
        notes=payload.notes,
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Interview question not found")
    return session


@interview_router.get("/analytics", response_model=InterviewAnalyticsOut)
async def interview_analytics() -> InterviewAnalyticsOut:
    return await get_interview_analytics(get_db(), get_settings())
