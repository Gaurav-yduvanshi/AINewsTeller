"""Strict Pydantic schemas for LLM JSON Schema constrained output and enrichment results."""

from typing import Any, Literal
from pydantic import BaseModel, Field

InterviewTrack = Literal["applied_ml", "system_design", "research", "industry"]
PrepLevel = Literal["understand", "explain", "apply"]
QuestionDifficulty = Literal["Core", "Deep Dive", "Staff/Design"]
QuestionType = Literal[
    "fundamental",
    "technical",
    "implementation",
    "system_design",
    "critical_thinking",
]


class RubricLLMOut(BaseModel):
    technical_depth: float = Field(ge=0.0, le=10.0)
    industry_relevance: float = Field(ge=0.0, le=10.0)
    interview_applicability: float = Field(ge=0.0, le=10.0)
    novelty: float = Field(ge=0.0, le=10.0)
    implementation_relevance: float = Field(ge=0.0, le=10.0)


class InterviewQuestionLLMOut(BaseModel):
    track: InterviewTrack
    level: PrepLevel
    difficulty: QuestionDifficulty
    question_type: QuestionType
    question: str = Field(min_length=8)
    answer_framework: list[str] = Field(min_length=1, max_length=6)
    follow_up: str = Field(default="")


class NewsSummaryLLMOut(BaseModel):
    what_happened: str = Field(min_length=10)
    technical_details: list[str] = Field(min_length=1, max_length=6)
    why_it_matters: str = Field(min_length=10)
    coverage_differences: str = Field(default="")
    limitations_or_gap_notice: str = Field(default="")


class PaperSummaryLLMOut(BaseModel):
    problem_statement: str = Field(min_length=10)
    core_method: str = Field(min_length=10)
    key_results: list[str] = Field(min_length=1, max_length=6)
    limitations_and_takeaway: str = Field(min_length=10)
    limitations_or_gap_notice: str = Field(default="")


class RepoSummaryLLMOut(BaseModel):
    what_it_does: str = Field(min_length=10)
    technical_highlights: list[str] = Field(min_length=1, max_length=6)
    practical_use_cases: str = Field(min_length=10)
    limitations_or_gap_notice: str = Field(default="")


class NewsEnrichmentLLMOut(BaseModel):
    summary_short: str = Field(min_length=10)
    summary_detailed: NewsSummaryLLMOut
    topics: list[str] = Field(min_length=1, max_length=6)
    importance_score: float = Field(ge=1.0, le=10.0)
    rubric: RubricLLMOut
    interview_tracks: list[InterviewTrack] = Field(min_length=1, max_length=4)
    why_interviewers_care: str = Field(min_length=10)
    key_concepts: list[str] = Field(min_length=1, max_length=8)
    system_design_angle: str = Field(default="")
    questions: list[InterviewQuestionLLMOut] = Field(min_length=3, max_length=6)


class PaperEnrichmentLLMOut(BaseModel):
    summary_short: str = Field(min_length=10)
    summary_detailed: PaperSummaryLLMOut
    topics: list[str] = Field(min_length=1, max_length=6)
    importance_score: float = Field(ge=1.0, le=10.0)
    rubric: RubricLLMOut
    interview_tracks: list[InterviewTrack] = Field(min_length=1, max_length=4)
    why_interviewers_care: str = Field(min_length=10)
    key_concepts: list[str] = Field(min_length=1, max_length=8)
    system_design_angle: str = Field(default="")
    questions: list[InterviewQuestionLLMOut] = Field(min_length=3, max_length=6)


class RepoEnrichmentLLMOut(BaseModel):
    summary_short: str = Field(min_length=10)
    summary_detailed: RepoSummaryLLMOut
    topics: list[str] = Field(min_length=1, max_length=6)
    importance_score: float = Field(ge=1.0, le=10.0)
    rubric: RubricLLMOut
    interview_tracks: list[InterviewTrack] = Field(min_length=1, max_length=4)
    why_interviewers_care: str = Field(min_length=10)
    key_concepts: list[str] = Field(min_length=1, max_length=8)
    system_design_angle: str = Field(default="")
    questions: list[InterviewQuestionLLMOut] = Field(min_length=3, max_length=6)


class UnifiedEnrichmentResult(BaseModel):
    """Normalized internal result produced by either an LLM provider or deterministic fallback."""

    summary_short: str
    summary_detailed: dict[str, Any]
    topics: list[str]
    importance_score: float
    interview_score: float
    score_source: Literal["llm", "heuristic"]
    rubric: dict[str, float]
    interview_tracks: list[str]
    why_interviewers_care: str
    key_concepts: list[str]
    system_design_angle: str = ""
    questions: list[InterviewQuestionLLMOut]
    enrichment_mode: str
    enrichment_status: Literal["enriched", "fallback"]
