"""Mastery from stored evidence, recommendations, analytics aggregates."""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import (
    Concept,
    Course,
    Document,
    Exam,
    ExamAnswer,
    Flashcard,
    Message,
    ReviewLog,
    StudySession,
)
from . import mastery as M


def course_mastery(db: Session, user_id: uuid.UUID, course_id: uuid.UUID, now: datetime | None = None
                   ) -> dict[uuid.UUID, M.TopicMastery]:
    now = now or datetime.now(UTC)
    events: dict[uuid.UUID, list[M.Evidence]] = defaultdict(list)
    for cid, q, at in db.execute(select(ReviewLog.concept_id, ReviewLog.quality, ReviewLog.reviewed_at).where(
            ReviewLog.user_id == user_id, ReviewLog.course_id == course_id, ReviewLog.concept_id.is_not(None))):
        if cid is not None:
            events[cid].append(M.Evidence("flashcard", M.flashcard_outcome(q), at))
    for cid, score, at, diff in db.execute(select(ExamAnswer.concept_id, ExamAnswer.score, ExamAnswer.answered_at,
                                                  ExamAnswer.difficulty).where(
            ExamAnswer.user_id == user_id, ExamAnswer.course_id == course_id, ExamAnswer.concept_id.is_not(None))):
        if cid is not None:
            events[cid].append(M.Evidence("exam", score, at, diff))
    concepts = db.scalars(select(Concept.id).where(Concept.user_id == user_id, Concept.course_id == course_id))
    return {cid: M.compute_mastery(events.get(cid, []), now) for cid in concepts}


def topic_rows(db: Session, user_id: uuid.UUID, course_id: uuid.UUID) -> list[dict]:
    ms = course_mastery(db, user_id, course_id)
    due = dict(db.execute(select(Flashcard.concept_id, func.count()).where(
        Flashcard.user_id == user_id, Flashcard.course_id == course_id, Flashcard.due_at <= datetime.now(UTC),
        Flashcard.concept_id.is_not(None)).group_by(Flashcard.concept_id)).all())
    rows = []
    for c in db.scalars(select(Concept).where(Concept.user_id == user_id, Concept.course_id == course_id)):
        m = ms[c.id]
        rows.append({"concept_id": c.id, "name": c.name, "importance": c.importance, "mastery": m.mastery,
                     "confidence": m.confidence, "lower": m.lower, "status": m.status, "n_events": m.n_events,
                     "due_cards": int(due.get(c.id, 0)), "target_difficulty": M.target_difficulty(m),
                     "explanation": m.explanation, "breakdown": m.breakdown})
    return sorted(rows, key=lambda r: (r["status"] == "unassessed", r["mastery"]))


def recommendations(db: Session, user_id: uuid.UUID, course: Course) -> list[dict]:
    rows = topic_rows(db, user_id, course.id)
    due_total = db.scalar(select(func.count()).select_from(Flashcard).where(
        Flashcard.user_id == user_id, Flashcard.course_id == course.id, Flashcard.due_at <= datetime.now(UTC))) or 0
    has_exam = bool(db.scalar(select(func.count()).select_from(Exam).where(
        Exam.user_id == user_id, Exam.course_id == course.id, Exam.status == "submitted")))
    dte = (course.exam_date - date.today()).days if course.exam_date else None
    recs = M.recommend(rows, due_cards=due_total, days_to_exam=dte, has_exam_history=has_exam)
    if not db.scalar(select(func.count()).select_from(Document).where(Document.course_id == course.id, Document.status == "ready")):
        recs.insert(0, {"kind": "upload", "priority": 1.0, "title": "Upload course materials", "concept_id": None,
                        "reason": "Everything in ScholarFlow is generated from your documents."})
    return recs


def course_stats(db: Session, user_id: uuid.UUID, course_id: uuid.UUID) -> dict:
    """Cheap per-course summary used on the courses list and course overview."""
    now = datetime.now(UTC)
    docs = db.execute(select(Document.status, func.count()).where(Document.course_id == course_id).group_by(Document.status)).all()
    dstat = dict(docs)
    cards = db.scalar(select(func.count()).select_from(Flashcard).where(Flashcard.course_id == course_id)) or 0
    due = db.scalar(select(func.count()).select_from(Flashcard).where(Flashcard.course_id == course_id, Flashcard.due_at <= now)) or 0
    ms = course_mastery(db, user_id, course_id)
    assessed = [m for m in ms.values() if m.status != "unassessed"]
    avg = sum(m.mastery for m in assessed) / len(assessed) if assessed else None
    return {"documents": sum(dstat.values()), "documents_ready": dstat.get("ready", 0), "documents_failed": dstat.get("failed", 0),
            "documents_processing": dstat.get("processing", 0) + dstat.get("queued", 0),
            "flashcards": cards, "flashcards_due": due, "topics": len(ms), "topics_assessed": len(assessed),
            "avg_mastery": round(avg, 3) if avg is not None else None,
            "progress": round(len(assessed) / len(ms), 3) if ms else 0.0}


def daily_activity(db: Session, user_id: uuid.UUID, course_id: uuid.UUID | None, days: int = 30) -> list[dict]:
    since = datetime.now(UTC) - timedelta(days=days - 1)
    since = since.replace(hour=0, minute=0, second=0, microsecond=0)
    out: dict[date, dict[str, int]] = {(since + timedelta(days=i)).date(): {"reviews": 0, "questions": 0, "tutor": 0, "sessions": 0}
                                       for i in range(days)}

    def add(kind: str, col, extra_where):
        day = func.date_trunc("day", col)
        q = select(day, func.count()).where(*extra_where, col >= since).group_by(day)
        for d, n in db.execute(q):
            if d.date() in out:
                out[d.date()][kind] += n

    def cf(m):
        return ([m.user_id == user_id] + ([m.course_id == course_id] if course_id else []))
    add("reviews", ReviewLog.reviewed_at, cf(ReviewLog))
    add("questions", ExamAnswer.answered_at, cf(ExamAnswer))
    mday = func.date_trunc("day", Message.created_at)
    q = select(mday, func.count()).where(
        Message.user_id == user_id, Message.role == "user", Message.created_at >= since)
    if course_id:
        from ..db.models import Conversation
        q = q.join(Conversation, Conversation.id == Message.conversation_id).where(Conversation.course_id == course_id)
    for d, n in db.execute(q.group_by(mday)):
        if d.date() in out:
            out[d.date()]["tutor"] += n
    add("sessions", StudySession.completed_at, cf(StudySession) + [StudySession.status == "done"])
    return [{"date": d.isoformat(), **v, "total": sum(v.values())} for d, v in sorted(out.items())]
