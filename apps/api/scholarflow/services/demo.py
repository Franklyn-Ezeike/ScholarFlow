"""Demo mode: seeds a clearly-labelled sample course from bundled public-domain-style notes written for this project.
Optionally simulates a learner's history (synthetic, deterministic) so analytics screens are populated."""
from __future__ import annotations

import hashlib
import random
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Course, Document, Flashcard
from .exams import generate_exam, grade_exam
from .flashcards import apply_review, generate_cards
from .graph import build_graph
from .ingestion import process_document
from .storage import get_storage

CORPUS = Path(__file__).resolve().parent.parent / "demo" / "corpus"
SAMPLE_NAME = "Introduction to Machine Learning (sample data)"


def seed_sample_course(db: Session, user_id: uuid.UUID, *, with_history: bool = True) -> Course:
    existing = db.scalar(select(Course).where(Course.user_id == user_id, Course.is_sample.is_(True)))
    if existing:
        return existing
    course = Course(user_id=user_id, name=SAMPLE_NAME, is_sample=True, color="#0ea5e9",
                    description="Sample data: short lecture notes bundled with ScholarFlow so you can explore every feature "
                                "without uploading anything. Delete this course at any time.",
                    exam_date=date.today() + timedelta(days=14))
    db.add(course)
    db.commit()
    for path in sorted(CORPUS.glob("*.md")):
        data = path.read_bytes()
        doc_id = uuid.uuid4()
        key = f"{user_id}/{course.id}/{doc_id}/{path.name}"
        get_storage().put(key, data, "text/plain")
        db.add(Document(id=doc_id, user_id=user_id, course_id=course.id, filename=path.name, content_type="text/plain",
                        size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), storage_key=key,
                        page_kind="section", is_sample=True))
        db.commit()
        process_document(doc_id)  # synchronous: the sample corpus is tiny
    build_graph(db, user_id, course.id)
    generate_cards(db, user_id, course.id, count=16, document_ids=None, topic=None)
    if with_history:
        simulate_history(db, user_id, course)
    return course


def simulate_history(db: Session, user_id: uuid.UUID, course: Course, seed: int = 7) -> None:
    """SYNTHETIC history: backdated reviews and two exam attempts so charts are populated. Deterministic via `seed`."""
    rng = random.Random(seed)
    now = datetime.now(UTC)
    cards = list(db.scalars(select(Flashcard).where(Flashcard.course_id == course.id)))
    for c in cards:  # pretend the cards were created 13 days ago so they are reviewable in the simulated past
        c.due_at = now - timedelta(days=13)
        c.created_at = now - timedelta(days=13)
    db.commit()
    skill = {c.id: rng.uniform(0.35, 0.95) for c in cards}
    for day in range(12, 0, -1):
        t = now - timedelta(days=day, hours=rng.randint(0, 6))
        for c in cards:
            if c.due_at <= t and rng.random() < 0.9:
                p = skill[c.id]
                quality = 5 if rng.random() < p * 0.35 else 4 if rng.random() < p else 3 if rng.random() < 0.5 else 1
                apply_review(db, c, quality, now=t + timedelta(minutes=rng.randint(0, 40)))
                skill[c.id] = min(0.97, skill[c.id] + 0.03)
    for days_ago, p_correct in ((9, 0.5), (3, 0.7)):
        exam, _ = generate_exam(db, user_id, course.id, count=8, types=["mcq", "tf", "short"], difficulty="adaptive",
                                time_limit_min=15, document_ids=None, topic=None, title="Sample practice exam")
        when = now - timedelta(days=days_ago)
        exam.started_at = when - timedelta(minutes=9)
        responses = {}
        for q in exam.questions:
            if q.qtype == "short":
                responses[q.id] = q.answer if rng.random() < p_correct else "not sure"
            elif rng.random() < p_correct:
                responses[q.id] = q.answer
            else:
                responses[q.id] = ("0" if q.answer != "0" else "1") if q.qtype == "mcq" else ("false" if q.answer == "true" else "true")
        grade_exam(db, exam, responses, now=when)
    db.commit()


