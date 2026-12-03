"""Honest deterministic NLP/heuristic fallback analyzer (zero API key required)."""

import re
from typing import Any

from app.enrichment.schemas import (
    InterviewQuestionLLMOut,
    UnifiedEnrichmentResult,
)
from app.enrichment.taxonomy import (
    NUMERIC_METRIC_RE,
    TRACK_LABELS,
    classify_interview_tracks,
    classify_topics,
    compute_heuristic_rubric,
    extract_key_concepts,
)
from app.ingestion.quality import TECHNICAL_SIGNAL_TERMS

INSUFFICIENT_DETAILS_NOTICE = "Technical details are insufficient in the available source material."
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def _split_clean_sentences(text: str) -> list[str]:
    """Split text into meaningful non-trivial sentences."""
    raw = (text or "").strip()
    if not raw:
        return []
    parts = [s.strip() for s in SENTENCE_SPLIT_RE.split(raw) if len(s.strip()) >= 25]
    return parts


def _score_sentence(sentence: str, idx: int) -> float:
    """Rank extracted sentences by lead position, technical density, and numeric metrics."""
    lower = sentence.lower()
    pos_score = max(0.0, 1.5 - idx * 0.15)
    tech_hits = sum(1 for t in TECHNICAL_SIGNAL_TERMS if t in lower)
    metric_hits = len(NUMERIC_METRIC_RE.findall(sentence))
    return pos_score + tech_hits * 0.65 + metric_hits * 0.8


def _top_sentences(sentences: list[str], limit: int = 4) -> list[str]:
    if not sentences:
        return []
    indexed = list(enumerate(sentences))
    ranked = sorted(indexed, key=lambda pair: _score_sentence(pair[1], pair[0]), reverse=True)
    chosen_indices = sorted(idx for idx, _ in ranked[:limit])
    return [sentences[idx] for idx in chosen_indices]


def enrich_item_deterministic(item: dict[str, Any], metadata: dict[str, Any]) -> UnifiedEnrichmentResult:
    """Deterministically enrich a news article, research paper, or repo without inventing claims."""
    title = str(item.get("title") or "").strip()
    item_type = str(item.get("item_type") or "news")
    raw_content = str(item.get("raw_content") or "").strip()
    raw_snippet = str(item.get("raw_snippet") or "").strip()
    extraction_status = str(item.get("extraction_status") or "pending")
    quality_score = float(item.get("content_quality_score") or 0.0)

    best_text = raw_content if len(raw_content) >= len(raw_snippet) else raw_snippet
    insufficient = (
        extraction_status == "failed"
        or quality_score < 0.35
        or len(best_text) < 180
    )

    sentences = _split_clean_sentences(best_text)
    lead_sentence = sentences[0] if sentences else (best_text[:280] if best_text else title)
    top_tech = _top_sentences(sentences, limit=4)

    topics = classify_topics(title, best_text)
    tracks = classify_interview_tracks(title, best_text, item_type)
    concepts = extract_key_concepts(title, best_text)
    if not concepts:
        concepts = topics[:3]

    rubric, interview_score = compute_heuristic_rubric(
        title=title,
        text=best_text,
        item_type=item_type,
        quality_score=quality_score,
        metadata=metadata,
    )

    related_headlines = metadata.get("related_headlines") or []
    coverage_diff = (
        f"Also covered by related outlets: {'; '.join(related_headlines[:3])}."
        if related_headlines
        else ""
    )

    gap_notice = INSUFFICIENT_DETAILS_NOTICE if insufficient else ""

    if item_type == "paper":
        problem_stmt = (
            sentences[0]
            if sentences
            else (INSUFFICIENT_DETAILS_NOTICE if insufficient else best_text[:280])
        )
        core_method = (
            sentences[1]
            if len(sentences) > 1
            else (
                INSUFFICIENT_DETAILS_NOTICE
                if insufficient
                else "See the linked arXiv PDF for full architectural and training details."
            )
        )
        metric_sentences = [s for s in sentences if NUMERIC_METRIC_RE.search(s)]
        key_results = (
            metric_sentences[:3]
            if metric_sentences
            else (top_tech[:2] if not insufficient and top_tech else [INSUFFICIENT_DETAILS_NOTICE])
        )
        limitations = (
            INSUFFICIENT_DETAILS_NOTICE
            if insufficient
            else "Extractive summary from paper abstract; verify full experimental setup, baselines, and ablations in the PDF."
        )
        summary_detailed: dict[str, Any] = {
            "problem_statement": problem_stmt,
            "core_method": core_method,
            "key_results": key_results,
            "limitations_and_takeaway": limitations,
            "limitations_or_gap_notice": gap_notice,
        }
    elif item_type == "repo":
        summary_detailed = {
            "what_it_does": lead_sentence or title,
            "technical_highlights": (
                top_tech[:3]
                if not insufficient and top_tech
                else [INSUFFICIENT_DETAILS_NOTICE]
            ),
            "practical_use_cases": (
                f"Repository language: {metadata.get('language', 'Unknown')}. "
                f"GitHub stars ({metadata.get('github_stars', 0)}) indicate community interest; "
                "inspect license, tests, and benchmarks before production adoption."
            ),
            "limitations_or_gap_notice": gap_notice,
        }
    else:
        details_list = (
            top_tech[:4]
            if not insufficient and top_tech
            else [INSUFFICIENT_DETAILS_NOTICE]
        )
        why_matters = (
            sentences[-1]
            if len(sentences) > 1 and not insufficient
            else (
                INSUFFICIENT_DETAILS_NOTICE
                if insufficient
                else f"Relevant to {', '.join(topics[:2])} workflows; inspect the primary source for full specifications."
            )
        )
        summary_detailed = {
            "what_happened": lead_sentence or title,
            "technical_details": details_list,
            "why_it_matters": why_matters,
            "coverage_differences": coverage_diff,
            "limitations_or_gap_notice": gap_notice,
        }

    summary_short = (
        f"{lead_sentence[:240]} ({INSUFFICIENT_DETAILS_NOTICE})"
        if insufficient
        else (lead_sentence[:300] or title)
    )

    primary_track = tracks[0]
    secondary_track = tracks[1] if len(tracks) > 1 else "system_design"
    concept_str = ", ".join(concepts[:3])
    grounded_note = (
        INSUFFICIENT_DETAILS_NOTICE
        if insufficient
        else f"Grounded in source text: {lead_sentence[:200]}"
    )

    questions = [
        InterviewQuestionLLMOut(
            track=primary_track,  # type: ignore[arg-type]
            level="understand",
            difficulty="Core",
            question_type="fundamental",
            question=f"What core problem does '{title}' address, and how do {concept_str} fit into it?",
            answer_framework=[
                grounded_note,
                f"Identify the key concepts involved: {concept_str}.",
                "Clarify what is directly stated in the source vs what requires checking primary documentation.",
            ],
            follow_up=f"Which baseline or legacy workflow is being improved here in {TRACK_LABELS.get(primary_track, primary_track)}?",
        ),
        InterviewQuestionLLMOut(
            track=primary_track,  # type: ignore[arg-type]
            level="explain",
            difficulty="Deep Dive",
            question_type="technical",
            question=f"How would you explain the technical mechanism and trade-offs behind '{title}' compared with existing approaches?",
            answer_framework=(
                [
                    INSUFFICIENT_DETAILS_NOTICE,
                    "State explicitly what architectural, training, or benchmark evidence you would verify in the original source before making design claims.",
                ]
                if insufficient
                else [
                    f"Walk through the key reported details: {top_tech[0][:180] if top_tech else lead_sentence[:180]}",
                    f"Contrast {concept_str} against standard alternatives in terms of quality, latency, and complexity.",
                ]
            ),
            follow_up="What ablation or evaluation metric would convince you this generalizes beyond the reported setting?",
        ),
        InterviewQuestionLLMOut(
            track=secondary_track,  # type: ignore[arg-type]
            level="apply",
            difficulty="Staff/Design",
            question_type="system_design",
            question=f"If you had to integrate ideas from '{title}' into a production AI system, what architecture, SLA metrics, and failure modes would you design around?",
            answer_framework=[
                f"Define target latency, throughput, and accuracy/eval gates relevant to {concept_str}.",
                "Plan fallback routing, observability, and regression testing before full rollout.",
                "Highlight cost, memory footprint, and operational complexity trade-offs."
                if not insufficient
                else f"{INSUFFICIENT_DETAILS_NOTICE} Treat implementation numbers as unknowns to benchmark in staging.",
            ],
            follow_up="What monitoring alerts would detect silent degradation after deployment?",
        ),
    ]

    importance = round(min(10.0, max(2.0, interview_score * 0.75 + quality_score * 2.5)), 2)

    return UnifiedEnrichmentResult(
        summary_short=summary_short,
        summary_detailed=summary_detailed,
        topics=topics,
        importance_score=importance,
        interview_score=interview_score,
        score_source="heuristic",
        rubric=rubric,
        interview_tracks=tracks,
        why_interviewers_care=(
            f"Heuristic estimate ({TRACK_LABELS.get(primary_track, primary_track)}): "
            + (
                INSUFFICIENT_DETAILS_NOTICE
                if insufficient
                else f"Connects {concept_str} to practical {TRACK_LABELS.get(primary_track, primary_track)} trade-offs."
            )
        ),
        key_concepts=concepts,
        system_design_angle=(
            INSUFFICIENT_DETAILS_NOTICE
            if insufficient
            else f"Evaluate latency, memory, and reliability trade-offs when applying {concept_str} at scale."
        ),
        questions=questions,
        enrichment_mode="Deterministic",
        enrichment_status="fallback",
    )
