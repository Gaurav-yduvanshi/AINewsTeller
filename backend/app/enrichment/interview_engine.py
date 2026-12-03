"""Interview Prep Radar engine: 5-dimension radar queries, Daily Challenge, SM-2 spaced repetition, and analytics."""

from datetime import datetime, timedelta, timezone
import json
from typing import Any

from app.config import Settings
from app.db.database import Database, utc_now_iso
from app.enrichment.taxonomy import TRACK_LABELS
from app.ingestion.service import _row_to_item_out, current_digest_date
from app.schemas import (
    DailyChallengeResponse,
    InterviewAnalyticsOut,
    InterviewQuestionOut,
    InterviewRadarItemOut,
    InterviewRadarResponse,
    ItemSourceOut,
    LevelStatsOut,
    PracticeSessionOut,
    TrackStatsOut,
    WeakTopicOut,
)

CONFIDENCE_TO_SM2_Q = {1: 0, 2: 2, 3: 3, 4: 4, 5: 5}


def compute_sm2_schedule(
    *,
    confidence_rating: int,
    repetitions: int,
    interval_days: int,
    ease_factor: float,
    now: datetime | None = None,
) -> tuple[str, float, int, int]:
    """Compute next SM-2 review timestamp, ease_factor, interval_days, and repetitions."""
    if confidence_rating not in CONFIDENCE_TO_SM2_Q:
        raise ValueError("confidence_rating must be between 1 and 5")

    current_time = now.astimezone(timezone.utc) if now else datetime.now(timezone.utc)
    q = CONFIDENCE_TO_SM2_Q[confidence_rating]

    if q < 3:
        next_reps = 0
        next_interval = 1
    else:
        if repetitions <= 0:
            next_interval = 1
        elif repetitions == 1:
            next_interval = 6
        else:
            next_interval = max(1, round(interval_days * ease_factor))
        next_reps = repetitions + 1

    new_ease = ease_factor + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    new_ease = round(max(1.3, new_ease), 3)
    next_review = (current_time + timedelta(days=next_interval)).isoformat()
    return (next_review, new_ease, next_interval, next_reps)


def _is_question_due(next_review_at: str | None, now_iso: str) -> bool:
    if not next_review_at:
        return True
    return next_review_at <= now_iso


def _row_to_question_out(row: Any, now_iso: str) -> InterviewQuestionOut:
    return InterviewQuestionOut(
        id=int(row["id"]),
        item_id=int(row["item_id"]),
        item_title=str(row["item_title"] or ""),
        item_type=row["item_type"],
        item_url=str(row["item_url"] or ""),
        digest_date=str(row["digest_date"] or ""),
        interview_score=float(row["interview_score"] or 0.0),
        enrichment_mode=str(row["enrichment_mode"] or "Deterministic"),
        track=row["track"],
        level=row["level"],
        difficulty=row["difficulty"],
        question_type=row["question_type"],
        question=row["question"],
        answer_framework=json.loads(row["answer_framework_json"] or "[]"),
        follow_up=row["follow_up"] or "",
        topics=json.loads(row["topics_json"] or "[]"),
        score_source=row["score_source"] or "heuristic",
        next_review_at=row["next_review_at"],
        ease_factor=float(row["ease_factor"]),
        interval_days=int(row["interval_days"]),
        repetitions=int(row["repetitions"]),
        last_practiced_at=row["last_practiced_at"],
        is_due=_is_question_due(row["next_review_at"], now_iso),
    )


async def list_interview_questions(
    db: Database,
    *,
    track: str | None = None,
    level: str | None = None,
    difficulty: str | None = None,
    question_type: str | None = None,
    topic: str | None = None,
    date: str | None = None,
    due_only: bool = False,
    limit: int = 100,
    offset: int = 0,
    now_iso: str | None = None,
) -> list[InterviewQuestionOut]:
    """Query interview questions with rich filters and item metadata."""
    current_iso = now_iso or utc_now_iso()
    clauses = ["1=1"]
    params: list[Any] = []

    if track:
        clauses.append("q.track = ?")
        params.append(track)
    if level:
        clauses.append("q.level = ?")
        params.append(level)
    if difficulty:
        clauses.append("q.difficulty = ?")
        params.append(difficulty)
    if question_type:
        clauses.append("q.question_type = ?")
        params.append(question_type)
    if date:
        clauses.append("i.digest_date = ?")
        params.append(date)
    if due_only:
        clauses.append("(q.next_review_at IS NULL OR q.next_review_at <= ?)")
        params.append(current_iso)

    where_sql = " AND ".join(clauses)

    async with db.connect() as conn:
        cur = await conn.execute(
            f"""
            SELECT q.*,
                   i.title AS item_title,
                   i.item_type AS item_type,
                   i.url AS item_url,
                   i.digest_date AS digest_date,
                   i.interview_score AS interview_score,
                   i.enrichment_mode AS enrichment_mode
            FROM interview_questions q
            JOIN items i ON i.id = q.item_id
            WHERE {where_sql}
            ORDER BY
                CASE WHEN q.next_review_at IS NOT NULL AND q.next_review_at <= ? THEN 0
                     WHEN q.last_practiced_at IS NULL THEN 1
                     ELSE 2 END,
                i.interview_score DESC,
                q.id ASC
            """,
            (*params, current_iso),
        )
        rows = await cur.fetchall()

    results = [_row_to_question_out(r, current_iso) for r in rows]
    if topic:
        topic_lower = topic.strip().lower()
        results = [
            q for q in results if any(t.lower() == topic_lower for t in q.topics)
        ]

    return results[offset : offset + limit]


async def get_daily_challenge(
    db: Database,
    settings: Settings,
    *,
    date: str | None = None,
    size: int = 5,
    now_iso: str | None = None,
) -> DailyChallengeResponse:
    """Select up to 5 curated daily challenge questions mixing due reviews and today's top developments."""
    current_iso = now_iso or utc_now_iso()
    async with db.connect() as conn:
        target_date = date
        if not target_date:
            cur = await conn.execute("SELECT digest_date FROM items ORDER BY digest_date DESC LIMIT 1")
            latest = await cur.fetchone()
            target_date = latest["digest_date"] if latest else current_digest_date(settings)

        cur = await conn.execute(
            """
            SELECT q.*,
                   i.title AS item_title,
                   i.item_type AS item_type,
                   i.url AS item_url,
                   i.digest_date AS digest_date,
                   i.interview_score AS interview_score,
                   i.enrichment_mode AS enrichment_mode
            FROM interview_questions q
            JOIN items i ON i.id = q.item_id
            ORDER BY i.interview_score DESC, q.id ASC
            """
        )
        all_rows = [_row_to_question_out(r, current_iso) for r in await cur.fetchall()]

    if not all_rows:
        return DailyChallengeResponse(digest_date=target_date, due_included=0, new_included=0, questions=[])

    # 1. Overdue spaced-repetition reviews (up to 2 slots)
    overdue = sorted(
        [q for q in all_rows if q.last_practiced_at is not None and q.is_due],
        key=lambda q: q.next_review_at or "",
    )
    selected: list[InterviewQuestionOut] = []
    selected_ids: set[int] = set()
    used_items: set[int] = set()
    used_tracks: set[str] = set()

    for q in overdue[: min(2, size)]:
        selected.append(q)
        selected_ids.add(q.id)
        used_items.add(q.item_id)
        used_tracks.add(q.track)

    due_included = len(selected)

    # 2. Highest-signal unpracticed questions from target_date prioritizing track + item diversity
    todays_candidates = [
        q for q in all_rows if q.digest_date == target_date and q.id not in selected_ids and q.last_practiced_at is None
    ]
    other_new = [
        q for q in all_rows if q.id not in selected_ids and q.last_practiced_at is None and q.digest_date != target_date
    ]

    for pool in (todays_candidates, other_new):
        # Pass 1: new item + unseen track
        for q in pool:
            if len(selected) >= size:
                break
            if q.item_id not in used_items and q.track not in used_tracks:
                selected.append(q)
                selected_ids.add(q.id)
                used_items.add(q.item_id)
                used_tracks.add(q.track)
        # Pass 2: new item regardless of track
        for q in pool:
            if len(selected) >= size:
                break
            if q.id not in selected_ids and q.item_id not in used_items:
                selected.append(q)
                selected_ids.add(q.id)
                used_items.add(q.item_id)

    # 3. Fill any remaining slots up to `size` from any remaining candidates
    for q in all_rows:
        if len(selected) >= size:
            break
        if q.id not in selected_ids:
            selected.append(q)
            selected_ids.add(q.id)

    new_included = sum(1 for q in selected if q.last_practiced_at is None)
    return DailyChallengeResponse(
        digest_date=target_date,
        due_included=due_included,
        new_included=new_included,
        questions=selected,
    )


async def record_practice_session(
    db: Database,
    question_id: int,
    *,
    confidence_rating: int,
    notes: str = "",
    now: datetime | None = None,
) -> PracticeSessionOut | None:
    """Log a practice session and advance the question's SM-2 spaced repetition state."""
    current_dt = now.astimezone(timezone.utc) if now else datetime.now(timezone.utc)
    current_iso = current_dt.isoformat()

    async with db.connect() as conn:
        cur = await conn.execute(
            """
            SELECT q.*,
                   i.title AS item_title,
                   i.item_type AS item_type,
                   i.url AS item_url,
                   i.digest_date AS digest_date,
                   i.interview_score AS interview_score,
                   i.enrichment_mode AS enrichment_mode
            FROM interview_questions q
            JOIN items i ON i.id = q.item_id
            WHERE q.id = ?
            """,
            (question_id,),
        )
        row = await cur.fetchone()
        if row is None:
            return None

        next_review_at, new_ease, new_interval, new_reps = compute_sm2_schedule(
            confidence_rating=confidence_rating,
            repetitions=int(row["repetitions"]),
            interval_days=int(row["interval_days"]),
            ease_factor=float(row["ease_factor"]),
            now=current_dt,
        )

        s_cur = await conn.execute(
            """
            INSERT INTO practice_sessions (question_id, practiced_at, confidence_rating, notes)
            VALUES (?, ?, ?, ?)
            """,
            (question_id, current_iso, confidence_rating, notes.strip()),
        )
        session_id = int(s_cur.lastrowid)

        await conn.execute(
            """
            UPDATE interview_questions
            SET next_review_at = ?,
                ease_factor = ?,
                interval_days = ?,
                repetitions = ?,
                last_practiced_at = ?
            WHERE id = ?
            """,
            (next_review_at, new_ease, new_interval, new_reps, current_iso, question_id),
        )
        await conn.commit()

        q_cur = await conn.execute(
            """
            SELECT q.*,
                   i.title AS item_title,
                   i.item_type AS item_type,
                   i.url AS item_url,
                   i.digest_date AS digest_date,
                   i.interview_score AS interview_score,
                   i.enrichment_mode AS enrichment_mode
            FROM interview_questions q
            JOIN items i ON i.id = q.item_id
            WHERE q.id = ?
            """,
            (question_id,),
        )
        updated_row = await q_cur.fetchone()
        assert updated_row is not None

        return PracticeSessionOut(
            session_id=session_id,
            question_id=question_id,
            confidence_rating=confidence_rating,
            practiced_at=current_iso,
            notes=notes.strip(),
            question=_row_to_question_out(updated_row, current_iso),
        )


def _compute_streak_days(session_timestamps: list[str], settings: Settings, now: datetime | None = None) -> int:
    """Count consecutive days (in configured timezone) ending today or yesterday with practice activity."""
    if not session_timestamps:
        return 0
    tz = settings.tz
    active_dates = set()
    for ts in session_timestamps:
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            active_dates.add(dt.astimezone(tz).date())
        except Exception:
            continue

    if not active_dates:
        return 0

    today = (now.astimezone(tz) if now else datetime.now(tz)).date()
    cursor_date = today if today in active_dates else (today - timedelta(days=1))
    if cursor_date not in active_dates:
        return 0

    streak = 0
    while cursor_date in active_dates:
        streak += 1
        cursor_date -= timedelta(days=1)
    return streak


async def get_interview_analytics(
    db: Database,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> InterviewAnalyticsOut:
    """Compute track mastery, level coverage, streak, and weak topics."""
    current_dt = now.astimezone(timezone.utc) if now else datetime.now(timezone.utc)
    current_iso = current_dt.isoformat()

    async with db.connect() as conn:
        q_cur = await conn.execute("SELECT * FROM interview_questions")
        questions = [dict(r) for r in await q_cur.fetchall()]

        s_cur = await conn.execute(
            "SELECT question_id, practiced_at, confidence_rating FROM practice_sessions ORDER BY practiced_at DESC"
        )
        sessions = [dict(r) for r in await s_cur.fetchall()]

    latest_conf_by_q: dict[int, int] = {}
    for s in sessions:
        qid = int(s["question_id"])
        if qid not in latest_conf_by_q:
            latest_conf_by_q[qid] = int(s["confidence_rating"])

    total_questions = len(questions)
    practiced_questions = sum(1 for q in questions if q["last_practiced_at"] is not None)
    due_questions = sum(1 for q in questions if _is_question_due(q["next_review_at"], current_iso))
    total_sessions = len(sessions)
    avg_confidence = (
        round(sum(s["confidence_rating"] for s in sessions) / total_sessions, 2)
        if total_sessions > 0
        else None
    )
    streak_days = _compute_streak_days([s["practiced_at"] for s in sessions], settings, now=current_dt)

    # Track stats across all 4 core tracks
    tracks_out: list[TrackStatsOut] = []
    for track_key, label in TRACK_LABELS.items():
        t_qs = [q for q in questions if q["track"] == track_key]
        t_prac = [q for q in t_qs if q["last_practiced_at"] is not None]
        t_due = [q for q in t_qs if _is_question_due(q["next_review_at"], current_iso)]
        confs = [latest_conf_by_q[int(q["id"])] for q in t_qs if int(q["id"]) in latest_conf_by_q]
        tracks_out.append(
            TrackStatsOut(
                track=track_key,
                label=label,
                total_questions=len(t_qs),
                practiced_questions=len(t_prac),
                due_questions=len(t_due),
                avg_confidence=round(sum(confs) / len(confs), 2) if confs else None,
            )
        )

    # Level stats
    levels_out: list[LevelStatsOut] = []
    for lvl in ("understand", "explain", "apply"):
        l_qs = [q for q in questions if q["level"] == lvl]
        l_prac = [q for q in l_qs if q["last_practiced_at"] is not None]
        levels_out.append(
            LevelStatsOut(level=lvl, total_questions=len(l_qs), practiced_questions=len(l_prac))
        )

    # Weak topic aggregation
    topic_buckets: dict[str, dict[str, Any]] = {}
    for q in questions:
        topics = json.loads(q["topics_json"] or "[]")
        qid = int(q["id"])
        is_prac = q["last_practiced_at"] is not None
        is_due = _is_question_due(q["next_review_at"], current_iso)
        conf = latest_conf_by_q.get(qid)
        for topic in topics:
            b = topic_buckets.setdefault(
                topic,
                {"total": 0, "practiced": 0, "due": 0, "confs": []},
            )
            b["total"] += 1
            if is_prac:
                b["practiced"] += 1
            if is_due:
                b["due"] += 1
            if conf is not None:
                b["confs"].append(conf)

    weak_topics: list[WeakTopicOut] = []
    for topic, b in topic_buckets.items():
        confs = b["confs"]
        avg_c = round(sum(confs) / len(confs), 2) if confs else None
        reason = ""
        if avg_c is not None and avg_c < 3.5:
            reason = f"Low confidence ({avg_c}/5)"
        elif b["practiced"] == 0:
            reason = "Not practiced yet"
        elif b["due"] > 0:
            reason = f"{b['due']} review(s) due"
        else:
            continue

        weak_topics.append(
            WeakTopicOut(
                topic=topic,
                total_questions=b["total"],
                practiced_questions=b["practiced"],
                due_questions=b["due"],
                avg_confidence=avg_c,
                weakness_reason=reason,
            )
        )

    weak_topics.sort(
        key=lambda w: (
            w.avg_confidence if w.avg_confidence is not None else 3.0,
            -w.due_questions,
            -w.total_questions,
        )
    )

    return InterviewAnalyticsOut(
        total_questions=total_questions,
        practiced_questions=practiced_questions,
        due_questions=due_questions,
        total_sessions=total_sessions,
        avg_confidence=avg_confidence,
        streak_days=streak_days,
        tracks=tracks_out,
        levels=levels_out,
        weak_topics=weak_topics[:8],
    )


async def get_interview_radar(
    db: Database,
    *,
    date: str | None = None,
    track: str | None = None,
    topic: str | None = None,
    min_score: float = 0.0,
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> InterviewRadarResponse:
    """Return interview-ranked items paired with their 5-dimension rubric and Level 1/2/3 questions."""
    current_iso = utc_now_iso()
    clauses = ["interview_score >= ?"]
    params: list[Any] = [min_score]

    if date:
        clauses.append("digest_date = ?")
        params.append(date)
    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(title LIKE ? OR summary_short LIKE ? OR metadata_json LIKE ?)")
        params.extend([like, like, like])

    where_sql = " AND ".join(clauses)

    async with db.connect() as conn:
        cur = await conn.execute(
            f"""
            SELECT * FROM items
            WHERE {where_sql}
            ORDER BY interview_score DESC, importance_score DESC, published_at DESC
            """,
            params,
        )
        item_rows = await cur.fetchall()

        item_ids = [int(r["id"]) for r in item_rows]
        sources_map: dict[int, list[ItemSourceOut]] = {iid: [] for iid in item_ids}
        questions_map: dict[int, list[InterviewQuestionOut]] = {iid: [] for iid in item_ids}

        if item_ids:
            placeholders = ",".join("?" for _ in item_ids)
            s_cur = await conn.execute(
                f"SELECT * FROM item_sources WHERE item_id IN ({placeholders}) ORDER BY id ASC",
                item_ids,
            )
            for s in await s_cur.fetchall():
                sources_map[int(s["item_id"])].append(
                    ItemSourceOut(
                        id=int(s["id"]),
                        source_slug=s["source_slug"],
                        source_name=s["source_name"],
                        url=s["url"],
                        title=s["title"],
                        relationship=s["relationship"],
                        discovered_at=s["discovered_at"],
                    )
                )

            q_cur = await conn.execute(
                f"""
                SELECT q.*,
                       i.title AS item_title,
                       i.item_type AS item_type,
                       i.url AS item_url,
                       i.digest_date AS digest_date,
                       i.interview_score AS interview_score,
                       i.enrichment_mode AS enrichment_mode
                FROM interview_questions q
                JOIN items i ON i.id = q.item_id
                WHERE q.item_id IN ({placeholders})
                ORDER BY CASE q.level WHEN 'understand' THEN 0 WHEN 'explain' THEN 1 ELSE 2 END, q.id ASC
                """,
                item_ids,
            )
            for qr in await q_cur.fetchall():
                questions_map[int(qr["item_id"])].append(_row_to_question_out(qr, current_iso))

    radar_items: list[InterviewRadarItemOut] = []
    for r in item_rows:
        iid = int(r["id"])
        item_out = _row_to_item_out(r, sources_map.get(iid, []))
        item_questions = questions_map.get(iid, [])
        item_out.questions = item_questions

        if track and track not in item_out.interview_tracks and not any(
            iq.track == track for iq in item_questions
        ):
            continue
        if topic:
            t_low = topic.strip().lower()
            if not any(t.lower() == t_low for t in item_out.topics):
                continue

        radar_items.append(InterviewRadarItemOut(item=item_out, questions=item_questions))

    total = len(radar_items)
    sliced = radar_items[offset : offset + limit]
    return InterviewRadarResponse(digest_date=date, total=total, items=sliced)
