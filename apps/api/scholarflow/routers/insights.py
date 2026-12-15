"""Mastery, knowledge graph, study planner, analytics, demo."""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.errors import AppError, Forbidden
from ..db.models import (
    Chunk,
    Concept,
    ConceptEdge,
    ConceptSource,
    Course,
    Document,
    Exam,
    Flashcard,
    StudyPlan,
    StudySession,
    User,
)
from ..db.session import get_db
from ..deps import current_user, owned, owned_course, rl_ai
from ..schemas import (
    AnalyticsOut,
    ConceptDetail,
    ConceptSourceOut,
    CourseStats,
    DemoSeedOut,
    GraphBuildOut,
    GraphEdge,
    GraphNode,
    GraphOut,
    OverviewOut,
    PlanIn,
    PlanOut,
    Recommendation,
    SessionOut,
    SessionPatch,
    TopicOut,
)
from ..services import planner as P
from ..services.demo import seed_sample_course
from ..services.graph import build_graph
from ..services.learning import course_stats, daily_activity, recommendations, topic_rows
from .courses import _course_out
from .study import flashcard_stats

router = APIRouter(tags=["insights"])


# ------------------------------------------------------------------ mastery
@router.get("/courses/{course_id}/mastery", response_model=list[TopicOut])
def mastery(c: Course = Depends(owned_course), user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [TopicOut(**r) for r in topic_rows(db, user.id, c.id)]


@router.get("/courses/{course_id}/recommendations", response_model=list[Recommendation])
def recs(c: Course = Depends(owned_course), user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [Recommendation(**r) for r in recommendations(db, user.id, c)]


# ------------------------------------------------------------------ graph
@router.post("/courses/{course_id}/graph/build", response_model=GraphBuildOut)
def graph_build(c: Course = Depends(owned_course), user: User = Depends(rl_ai), db: Session = Depends(get_db)):
    return GraphBuildOut(**build_graph(db, user.id, c.id))


@router.get("/courses/{course_id}/graph", response_model=GraphOut)
def graph(c: Course = Depends(owned_course), user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = {r["concept_id"]: r for r in topic_rows(db, user.id, c.id)}
    counts = dict(db.execute(select(ConceptSource.concept_id, func.count()).where(ConceptSource.user_id == user.id)
                             .group_by(ConceptSource.concept_id)).all())
    descs = dict(db.execute(select(Concept.id, Concept.description).where(Concept.course_id == c.id)).all())
    nodes = [GraphNode(id=k, name=r["name"], description=descs.get(k, ""),
                       importance=r["importance"], mastery=None if r["status"] == "unassessed" else r["mastery"],
                       status=r["status"], source_count=int(counts.get(k, 0))) for k, r in rows.items()]
    edges = db.scalars(select(ConceptEdge).where(ConceptEdge.course_id == c.id, ConceptEdge.user_id == user.id)).all()
    return GraphOut(nodes=nodes, edges=[GraphEdge(id=e.id, source=e.source_id, target=e.target_id, relation=e.relation,
                                                  weight=e.weight) for e in edges])


@router.get("/concepts/{concept_id}", response_model=ConceptDetail)
def concept_detail(concept_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = owned(db, Concept, concept_id, user)
    rows = {r["concept_id"]: r for r in topic_rows(db, user.id, c.course_id)}
    src = db.execute(select(Chunk, Document).join(ConceptSource, ConceptSource.chunk_id == Chunk.id)
                     .join(Document, Document.id == Chunk.document_id)
                     .where(ConceptSource.concept_id == c.id).order_by(Document.filename, Chunk.page).limit(12)).all()
    edges = db.scalars(select(ConceptEdge).where((ConceptEdge.source_id == c.id) | (ConceptEdge.target_id == c.id))).all()
    neighbors = []
    for e in edges:
        other_id = e.target_id if e.source_id == c.id else e.source_id
        other = db.get(Concept, other_id)
        if other is None:
            continue
        r = rows.get(other_id)
        neighbors.append({"id": str(other_id), "name": other.name, "relation": e.relation,
                          "direction": "out" if e.source_id == c.id else "in",
                          "mastery": r["mastery"] if r and r["status"] != "unassessed" else None})
    return ConceptDetail(id=c.id, name=c.name, description=c.description, importance=c.importance, topic=TopicOut(**rows[c.id]),
                         sources=[ConceptSourceOut(chunk_id=ch.id, document_id=d.id, filename=d.filename, page=ch.page,
                                                   page_kind=d.page_kind, snippet=ch.text[:300]) for ch, d in src],
                         neighbors=neighbors)


# ------------------------------------------------------------------ planner
@router.post("/courses/{course_id}/plans", response_model=PlanOut, status_code=201)
def create_plan(body: PlanIn, c: Course = Depends(owned_course), user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = date.today()
    if body.exam_date <= today:
        raise AppError("Exam date must be in the future.", code="invalid_exam_date")
    if (body.exam_date - today).days > 365:
        raise AppError("Plans are limited to 365 days ahead.", code="invalid_exam_date")
    rows = topic_rows(db, user.id, c.id)
    topics = [P.TopicInput(str(r["concept_id"]), r["name"], r["mastery"], r["importance"], r["due_cards"], r["status"]) for r in rows]
    planned = P.build_plan(today=today, exam_date=body.exam_date, minutes_per_day=body.minutes_per_day, topics=topics,
                           session_len=body.session_minutes)
    for old in db.scalars(select(StudyPlan).where(StudyPlan.course_id == c.id, StudyPlan.user_id == user.id)):
        db.delete(old)  # one active plan per course
    plan = StudyPlan(user_id=user.id, course_id=c.id, exam_date=body.exam_date, minutes_per_day=body.minutes_per_day,
                     config={"session_minutes": body.session_minutes, "topics": len(topics)})
    c.exam_date = body.exam_date
    db.add(plan)
    db.flush()
    for s in planned:
        db.add(StudySession(user_id=user.id, plan_id=plan.id, course_id=c.id,
                            concept_id=uuid.UUID(s.concept_id) if s.concept_id else None, scheduled_for=s.day,
                            minutes=s.minutes, activity=s.activity, title=s.title, rationale=s.rationale))
    db.commit()
    db.refresh(plan)
    return plan


@router.get("/courses/{course_id}/plans/current", response_model=PlanOut | None)
def current_plan(c: Course = Depends(owned_course), user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalar(select(StudyPlan).where(StudyPlan.course_id == c.id, StudyPlan.user_id == user.id)
                     .order_by(StudyPlan.created_at.desc()))


@router.delete("/plans/{plan_id}", status_code=204)
def delete_plan(plan_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(owned(db, StudyPlan, plan_id, user))
    db.commit()


@router.patch("/sessions/{session_id}", response_model=SessionOut)
def patch_session(session_id: uuid.UUID, body: SessionPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = owned(db, StudySession, session_id, user)
    s.status = body.status
    s.completed_at = datetime.now(UTC) if body.status == "done" else None
    db.commit()
    return s


# ------------------------------------------------------------------ analytics
@router.get("/courses/{course_id}/analytics", response_model=AnalyticsOut)
def course_analytics(c: Course = Depends(owned_course), user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = topic_rows(db, user.id, c.id)
    exams = db.scalars(select(Exam).where(Exam.course_id == c.id, Exam.user_id == user.id, Exam.status == "submitted")
                       .order_by(Exam.submitted_at)).all()
    history = [{"exam_id": str(e.id), "title": e.title, "submitted_at": e.submitted_at.isoformat() if e.submitted_at else None,
                "score": e.score, "max_score": e.max_score,
                "percent": round(100 * e.score / e.max_score, 1) if e.max_score and e.score is not None else None,
                "difficulty": e.config.get("difficulty")} for e in exams]
    dist = {"unassessed": 0, "weak": 0, "developing": 0, "strong": 0}
    for r in rows:
        dist[r["status"]] += 1
    return AnalyticsOut(course_id=c.id, course_name=c.name, stats=CourseStats(**course_stats(db, user.id, c.id)),
                        topics=[TopicOut(**r) for r in rows], exam_history=history,
                        flashcards=flashcard_stats(db, user.id, c.id), activity=daily_activity(db, user.id, c.id, 30),
                        recommendations=[Recommendation(**r) for r in recommendations(db, user.id, c)],
                        mastery_distribution=dist)


@router.get("/analytics/overview", response_model=OverviewOut)
def overview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    courses = db.scalars(select(Course).where(Course.user_id == user.id).order_by(Course.created_at.desc())).all()
    activity = daily_activity(db, user.id, None, 30)
    due = db.scalar(select(func.count()).select_from(Flashcard).where(Flashcard.user_id == user.id,
                                                                      Flashcard.due_at <= datetime.now(UTC))) or 0
    today = date.today()
    sessions = db.execute(select(StudySession, Course.name).join(Course, Course.id == StudySession.course_id).where(
        StudySession.user_id == user.id, StudySession.status == "pending", StudySession.scheduled_for >= today,
        StudySession.scheduled_for <= today + timedelta(days=7)).order_by(StudySession.scheduled_for).limit(8)).all()
    streak = 0
    by_day = {a["date"]: a["total"] for a in activity}
    d = today
    if by_day.get(d.isoformat(), 0) == 0:
        d -= timedelta(days=1)
    while by_day.get(d.isoformat(), 0) > 0:
        streak += 1
        d -= timedelta(days=1)
    return OverviewOut(courses=[_course_out(db, user, c) for c in courses], activity=activity, due_cards=due, streak_days=streak,
                       upcoming_sessions=[{"id": str(s.id), "course": name, "course_id": str(s.course_id), "date": s.scheduled_for.isoformat(),
                                           "title": s.title, "minutes": s.minutes, "activity": s.activity} for s, name in sessions])


# ------------------------------------------------------------------ demo
@router.post("/demo/seed", response_model=DemoSeedOut, status_code=201)
def demo_seed(with_history: bool = True, user: User = Depends(rl_ai), db: Session = Depends(get_db)):
    if not get_settings().demo_mode:
        raise Forbidden("Demo mode is disabled on this server (set DEMO_MODE=true).")
    course = seed_sample_course(db, user.id, with_history=with_history)
    return DemoSeedOut(course=_course_out(db, user, course),
                       note="SAMPLE DATA: bundled lecture notes" + (" and a synthetic, simulated study history." if with_history else "."))
