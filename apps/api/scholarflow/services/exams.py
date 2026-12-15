"""Practice-exam generation, timed sessions and grading (objective + structured AI/heuristic evaluation)."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.errors import Conflict
from ..db.models import Exam, ExamAnswer, ExamQuestion
from ..providers.llm import Usage
from . import mastery as M
from .flashcards import gather_material, source_ref
from .generation import GenSpec, get_generator
from .graph import get_or_create_concept
from .learning import course_mastery
from .textutil import norm_concept_name

POINTS = {"mcq": 1.0, "tf": 1.0, "short": 2.0}


def generate_exam(db: Session, user_id: uuid.UUID, course_id: uuid.UUID, *, count: int, types: list[str], difficulty: str,
                  time_limit_min: int | None, document_ids: list[uuid.UUID] | None, topic: str | None, title: str | None
                  ) -> tuple[Exam, dict]:
    passages, concepts, concept_map = gather_material(db, user_id, course_id, document_ids=document_ids, topic=topic)
    ms = course_mastery(db, user_id, course_id)
    by_name = {c.name: M.target_difficulty(ms[concept_map[norm_concept_name(c.name)].id])
               for c in concepts if norm_concept_name(c.name) in concept_map and concept_map[norm_concept_name(c.name)].id in ms}
    gen, usage = get_generator(), Usage()
    spec = GenSpec(count=count, types=types, difficulty=difficulty, difficulty_for=by_name, topic=topic)
    drafts = gen.questions(passages, concepts, spec, usage)
    exam = Exam(user_id=user_id, course_id=course_id, title=title or (f"Practice exam: {topic}" if topic else "Practice exam"),
                config={"count": count, "types": types, "difficulty": difficulty, "topic": topic, "generator": gen.name,
                        "adaptive_targets": by_name if difficulty == "adaptive" else None},
                time_limit_s=time_limit_min * 60 if time_limit_min else None)
    db.add(exam)
    db.flush()
    for i, d in enumerate(drafts):
        concept = None
        if d.concept:
            concept = concept_map.get(norm_concept_name(d.concept)) or get_or_create_concept(db, user_id, course_id, d.concept)
        hit = passages[d.source - 1] if d.source else None
        db.add(ExamQuestion(user_id=user_id, exam_id=exam.id, concept_id=concept.id if concept else None, position=i,
                            qtype=d.qtype, prompt=d.prompt, options=d.options, answer=d.answer, explanation=d.explanation,
                            difficulty=d.difficulty, points=POINTS[d.qtype], sources=[source_ref(hit)] if hit else []))
    db.commit()
    db.refresh(exam)
    return exam, {"generator": gen.name, "questions": len(drafts),
                  "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens}}


def grade_exam(db: Session, exam: Exam, responses: dict[uuid.UUID, str], now: datetime | None = None) -> dict:
    if exam.status == "submitted":
        raise Conflict("This exam was already submitted.")
    now = now or datetime.now(UTC)
    gen, usage = get_generator(), Usage()
    total = got = 0.0
    for q in exam.questions:
        resp = (responses.get(q.id) or "").strip()
        graded_by, feedback, frac = "objective", "", 0.0
        if q.qtype in ("mcq", "tf"):
            frac = 1.0 if resp.lower() == q.answer.lower() else 0.0
            if not resp:
                feedback = "No answer given."
        else:
            if len(resp) < 2:
                feedback = "No answer given."
            else:
                res = gen.grade_short(q.prompt, q.answer, resp, usage)
                frac, feedback = res.score, res.feedback
                graded_by = "llm" if gen.generative else "heuristic"
        total += q.points
        got += q.points * frac
        db.add(ExamAnswer(user_id=exam.user_id, exam_id=exam.id, question_id=q.id, concept_id=q.concept_id,
                          course_id=exam.course_id, response=resp, score=frac, feedback=feedback, graded_by=graded_by,
                          difficulty=q.difficulty, answered_at=now))
    elapsed = (now - exam.started_at).total_seconds() if exam.started_at else None
    late = bool(exam.time_limit_s and elapsed and elapsed > exam.time_limit_s + 30)
    exam.status, exam.submitted_at, exam.score, exam.max_score = "submitted", now, round(got, 3), total
    exam.config = {**exam.config, "late": late, "elapsed_s": round(elapsed) if elapsed else None,
                   "grading_usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens}}
    db.commit()
    return {"late": late, "elapsed_s": elapsed}


def exam_answers(db: Session, exam_id: uuid.UUID) -> dict[uuid.UUID, ExamAnswer]:
    return {a.question_id: a for a in db.scalars(select(ExamAnswer).where(ExamAnswer.exam_id == exam_id))}
