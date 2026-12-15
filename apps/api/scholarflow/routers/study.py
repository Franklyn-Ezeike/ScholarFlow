"""Flashcards and practice exams."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from ..core.errors import AppError, Conflict
from ..db.models import Concept, Course, Exam, Flashcard, ReviewLog, User
from ..db.session import get_db
from ..deps import current_user, owned, owned_course, rl_ai
from ..schemas import (
    ExamGenIn,
    ExamOut,
    FlashcardGenIn,
    FlashcardGenOut,
    FlashcardIn,
    FlashcardOut,
    FlashcardPatch,
    FlashcardQueueItem,
    FlashcardStats,
    GenerationReport,
    QuestionOut,
    ReviewIn,
    ReviewOut,
    SubmitIn,
)
from ..services import sm2
from ..services.exams import exam_answers, generate_exam, grade_exam
from ..services.flashcards import apply_review, generate_cards

router = APIRouter(tags=["study"])


def _concept_check(db: Session, user: User, course_id: uuid.UUID, concept_id: uuid.UUID | None):
    if concept_id:
        c = owned(db, Concept, concept_id, user)
        if c.course_id != course_id:
            raise AppError("Concept belongs to a different course.", code="invalid_concept")


# ------------------------------------------------------------------ flashcards
@router.get("/courses/{course_id}/flashcards", response_model=list[FlashcardOut])
def list_cards(c: Course = Depends(owned_course), user: User = Depends(current_user), db: Session = Depends(get_db),
               concept_id: uuid.UUID | None = None, due_only: bool = False, limit: int = Query(500, le=1000)):
    q = select(Flashcard).where(Flashcard.course_id == c.id, Flashcard.user_id == user.id)
    if concept_id:
        q = q.where(Flashcard.concept_id == concept_id)
    if due_only:
        q = q.where(Flashcard.due_at <= datetime.now(UTC))
    return db.scalars(q.order_by(Flashcard.due_at).limit(limit)).all()


@router.post("/courses/{course_id}/flashcards", response_model=FlashcardOut, status_code=201)
def create_card(body: FlashcardIn, c: Course = Depends(owned_course), user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    _concept_check(db, user, c.id, body.concept_id)
    card = Flashcard(user_id=user.id, course_id=c.id, front=body.front.strip(), back=body.back.strip(),
                     concept_id=body.concept_id, origin="manual")
    db.add(card)
    db.commit()
    return card


@router.patch("/flashcards/{card_id}", response_model=FlashcardOut)
def patch_card(card_id: uuid.UUID, body: FlashcardPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    card = owned(db, Flashcard, card_id, user)
    data = body.model_dump(exclude_unset=True)
    if "concept_id" in data:
        _concept_check(db, user, card.course_id, data["concept_id"])
    for k, v in data.items():
        setattr(card, k, v)
    db.commit()
    return card


@router.delete("/flashcards/{card_id}", status_code=204)
def delete_card(card_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(owned(db, Flashcard, card_id, user))
    db.commit()


@router.post("/courses/{course_id}/flashcards/generate", response_model=FlashcardGenOut, status_code=201)
def gen_cards(body: FlashcardGenIn, c: Course = Depends(owned_course), user: User = Depends(rl_ai),
              db: Session = Depends(get_db)):
    cards, report = generate_cards(db, user.id, c.id, count=body.count, document_ids=body.document_ids, topic=body.topic)
    return FlashcardGenOut(cards=[FlashcardOut.model_validate(x) for x in cards], report=GenerationReport(**report))


@router.get("/courses/{course_id}/flashcards/queue", response_model=list[FlashcardQueueItem])
def queue(c: Course = Depends(owned_course), user: User = Depends(current_user), db: Session = Depends(get_db),
          limit: int = Query(20, ge=1, le=100)):
    rows = db.scalars(select(Flashcard).where(Flashcard.course_id == c.id, Flashcard.user_id == user.id,
                                              Flashcard.due_at <= datetime.now(UTC)).order_by(Flashcard.due_at).limit(limit)).all()
    return [FlashcardQueueItem(**FlashcardOut.model_validate(x).model_dump(),
                               next_intervals=sm2.preview(sm2.CardState(x.repetitions, x.ease, x.interval_days, x.lapses)))
            for x in rows]


@router.post("/flashcards/{card_id}/review", response_model=ReviewOut)
def review_card(card_id: uuid.UUID, body: ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    card = owned(db, Flashcard, card_id, user)
    log = apply_review(db, card, body.quality)
    return ReviewOut(card=FlashcardOut.model_validate(card), previous_interval=log.prev_interval, new_interval=log.new_interval)


@router.get("/courses/{course_id}/flashcards/stats", response_model=FlashcardStats)
def card_stats(c: Course = Depends(owned_course), user: User = Depends(current_user), db: Session = Depends(get_db)):
    return flashcard_stats(db, user.id, c.id)


def flashcard_stats(db: Session, user_id: uuid.UUID, course_id: uuid.UUID | None) -> FlashcardStats:
    now = datetime.now(UTC)
    cf = [Flashcard.user_id == user_id] + ([Flashcard.course_id == course_id] if course_id else [])
    rf = [ReviewLog.user_id == user_id] + ([ReviewLog.course_id == course_id] if course_id else [])
    total = db.scalar(select(func.count()).select_from(Flashcard).where(*cf)) or 0
    due = db.scalar(select(func.count()).select_from(Flashcard).where(*cf, Flashcard.due_at <= now)) or 0
    new = db.scalar(select(func.count()).select_from(Flashcard).where(*cf, Flashcard.repetitions == 0, Flashcard.last_reviewed_at.is_(None))) or 0
    mature = db.scalar(select(func.count()).select_from(Flashcard).where(*cf, Flashcard.interval_days >= 21)) or 0
    n_rev = db.scalar(select(func.count()).select_from(ReviewLog).where(*rf)) or 0
    ok = db.scalar(select(func.count()).select_from(ReviewLog).where(*rf, ReviewLog.quality >= 3)) or 0
    # retention = recall success on cards that had already been learned (previous interval >= 1 day)
    seen = db.scalar(select(func.count()).select_from(ReviewLog).where(*rf, ReviewLog.prev_interval >= 1)) or 0
    seen_ok = db.scalar(select(func.count()).select_from(ReviewLog).where(*rf, ReviewLog.prev_interval >= 1, ReviewLog.quality >= 3)) or 0
    since = now.replace(hour=0, minute=0, second=0, microsecond=0)
    hist_rows = db.execute(select(func.date_trunc("day", ReviewLog.reviewed_at).label("d"), func.count(),
                                  func.sum(cast(ReviewLog.quality >= 3, Integer)))
                           .where(*rf, ReviewLog.reviewed_at >= since - timedelta(days=60))
                           .group_by("d").order_by("d")).all()
    history = [{"date": d.date().isoformat(), "reviews": int(n), "correct": int(k or 0),
                "accuracy": round((k or 0) / n, 3) if n else None} for d, n, k in hist_rows]
    buckets = [("new", 0, 0), ("1-6d", 1, 6), ("7-20d", 7, 20), ("21-59d", 21, 59), ("60d+", 60, 10**6)]
    dist = []
    for label, lo, hi in buckets:
        n = db.scalar(select(func.count()).select_from(Flashcard).where(*cf, Flashcard.interval_days >= lo, Flashcard.interval_days <= hi)) or 0
        dist.append({"bucket": label, "count": n})
    return FlashcardStats(total=total, due=due, new=new, mature=mature, reviews_total=n_rev,
                          accuracy=round(ok / n_rev, 3) if n_rev else None,
                          retention=round(seen_ok / seen, 3) if seen else None, history=history, interval_distribution=dist)


# ------------------------------------------------------------------ exams
def _exam_out(db: Session, exam: Exam, *, include_questions: bool) -> ExamOut:
    out = ExamOut(id=exam.id, course_id=exam.course_id, title=exam.title, status=exam.status, time_limit_s=exam.time_limit_s,
                  started_at=exam.started_at, submitted_at=exam.submitted_at, score=exam.score, max_score=exam.max_score,
                  created_at=exam.created_at, config=exam.config, question_count=len(exam.questions))
    if include_questions:
        graded = exam.status == "submitted"
        answers = exam_answers(db, exam.id) if graded else {}
        names = dict(db.execute(select(Concept.id, Concept.name).where(Concept.id.in_([q.concept_id for q in exam.questions if q.concept_id]))).all()) if exam.questions else {}
        qs = []
        for q in exam.questions:
            item = QuestionOut(id=q.id, position=q.position, qtype=q.qtype, prompt=q.prompt, options=q.options,
                               difficulty=q.difficulty, points=q.points, concept_id=q.concept_id,
                               concept_name=names.get(q.concept_id) if q.concept_id else None)
            if graded:  # answer keys are never sent before submission
                a = answers.get(q.id)
                item.answer, item.explanation, item.sources = q.answer, q.explanation, q.sources
                if a:
                    item.response, item.score, item.feedback, item.graded_by = a.response, a.score, a.feedback, a.graded_by
            qs.append(item)
        out.questions = qs
    return out


@router.post("/courses/{course_id}/exams/generate", response_model=ExamOut, status_code=201)
def gen_exam(body: ExamGenIn, c: Course = Depends(owned_course), user: User = Depends(rl_ai), db: Session = Depends(get_db)):
    exam, _ = generate_exam(db, user.id, c.id, count=body.count, types=list(body.types), difficulty=body.difficulty,
                            time_limit_min=body.time_limit_min, document_ids=body.document_ids, topic=body.topic, title=body.title)
    if not exam.questions:
        raise AppError("Could not generate questions from this material. Try more documents or a different topic.",
                       code="generation_empty", status_code=422)
    return _exam_out(db, exam, include_questions=True)


@router.get("/courses/{course_id}/exams", response_model=list[ExamOut])
def list_exams(c: Course = Depends(owned_course), user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Exam).where(Exam.course_id == c.id, Exam.user_id == user.id).order_by(Exam.created_at.desc())).all()
    return [_exam_out(db, e, include_questions=False) for e in rows]


@router.get("/exams/{exam_id}", response_model=ExamOut)
def get_exam(exam_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _exam_out(db, owned(db, Exam, exam_id, user), include_questions=True)


@router.post("/exams/{exam_id}/start", response_model=ExamOut)
def start_exam(exam_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    exam = owned(db, Exam, exam_id, user)
    if exam.status == "submitted":
        raise Conflict("This exam was already submitted.")
    if exam.started_at is None:  # idempotent: the clock starts once, so a page refresh cannot reset the timer
        exam.started_at, exam.status = datetime.now(UTC), "in_progress"
        db.commit()
    return _exam_out(db, exam, include_questions=True)


@router.post("/exams/{exam_id}/submit", response_model=ExamOut)
def submit_exam(exam_id: uuid.UUID, body: SubmitIn, user: User = Depends(rl_ai), db: Session = Depends(get_db)):
    exam = owned(db, Exam, exam_id, user)
    valid = {q.id for q in exam.questions}
    responses = {a.question_id: a.response for a in body.answers if a.question_id in valid}
    grade_exam(db, exam, responses)
    return _exam_out(db, exam, include_questions=True)


@router.delete("/exams/{exam_id}", status_code=204)
def delete_exam(exam_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(owned(db, Exam, exam_id, user))
    db.commit()


