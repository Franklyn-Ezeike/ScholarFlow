"""Knowledge-graph construction: concepts + relations from course chunks (LLM or heuristic), stored relationally."""
from __future__ import annotations

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..db.models import Chunk, Concept, ConceptEdge, ConceptSource, Document, ExamAnswer, Flashcard, ReviewLog
from ..providers.llm import Usage
from .generation import get_generator
from .retrieval import Hit
from .textutil import norm_concept_name


def load_passages(db: Session, user_id: uuid.UUID, course_id: uuid.UUID, document_ids: list[uuid.UUID] | None = None,
                  limit: int = 600) -> list[Hit]:
    q = (select(Chunk, Document).join(Document, Document.id == Chunk.document_id)
         .where(Chunk.user_id == user_id, Chunk.course_id == course_id, Document.status == "ready")
         .order_by(Document.created_at, Chunk.chunk_index).limit(limit))
    if document_ids:
        q = q.where(Chunk.document_id.in_(document_ids))
    return [Hit(chunk_id=c.id, document_id=d.id, filename=d.filename, page=c.page, page_kind=d.page_kind,
                section=c.section, text=c.text, score=0.0, injection_score=c.injection_score)
            for c, d in db.execute(q).all()]


def get_or_create_concept(db: Session, user_id: uuid.UUID, course_id: uuid.UUID, name: str,
                          description: str = "", importance: float = 0.3) -> Concept:
    norm = norm_concept_name(name)
    c = db.scalar(select(Concept).where(Concept.course_id == course_id, Concept.norm_name == norm))
    if c is None:
        c = Concept(user_id=user_id, course_id=course_id, name=name.strip()[:200], norm_name=norm,
                    description=description, importance=importance)
        db.add(c)
        db.flush()
    return c


def build_graph(db: Session, user_id: uuid.UUID, course_id: uuid.UUID) -> dict:
    passages = load_passages(db, user_id, course_id)
    if not passages:
        return {"concepts": 0, "edges": 0, "generator": None, "usage": {"input_tokens": 0, "output_tokens": 0}}
    gen, usage = get_generator(), Usage()
    draft = gen.concepts(passages, usage)

    existing = {c.norm_name: c for c in db.scalars(select(Concept).where(Concept.course_id == course_id))}
    keep: dict[str, Concept] = {}
    for cd in draft.concepts:
        norm = norm_concept_name(cd.name)
        if not norm or norm in keep:
            continue
        c = existing.get(norm)
        if c is None:
            c = Concept(user_id=user_id, course_id=course_id, name=cd.name.strip()[:200], norm_name=norm)
            db.add(c)
        c.description, c.importance = cd.description, cd.importance
        keep[norm] = c
    db.flush()
    db.execute(delete(ConceptSource).where(ConceptSource.concept_id.in_([c.id for c in existing.values()] + [c.id for c in keep.values()])))
    for cd in draft.concepts:
        c = keep.get(norm_concept_name(cd.name))
        if c is None:
            continue
        for idx in set(cd.sources):
            if 1 <= idx <= len(passages):
                db.merge(ConceptSource(concept_id=c.id, chunk_id=passages[idx - 1].chunk_id, user_id=user_id))
    # stale concepts: delete only if no learning evidence references them
    for norm, c in existing.items():
        if norm not in keep:
            referenced = db.scalar(select(func.count()).select_from(Flashcard).where(Flashcard.concept_id == c.id)) or \
                db.scalar(select(func.count()).select_from(ReviewLog).where(ReviewLog.concept_id == c.id)) or \
                db.scalar(select(func.count()).select_from(ExamAnswer).where(ExamAnswer.concept_id == c.id))
            if not referenced:
                db.delete(c)
    db.execute(delete(ConceptEdge).where(ConceptEdge.course_id == course_id))
    seen: set[tuple[uuid.UUID, uuid.UUID]] = set()
    n_edges = 0
    for r in draft.relations:
        a, b = keep.get(norm_concept_name(r.source)), keep.get(norm_concept_name(r.target))
        if a is None or b is None or a.id == b.id or (a.id, b.id) in seen or (b.id, a.id) in seen:
            continue
        seen.add((a.id, b.id))
        db.add(ConceptEdge(user_id=user_id, course_id=course_id, source_id=a.id, target_id=b.id,
                           relation=r.relation[:80], weight=1.0))
        n_edges += 1
    db.commit()
    return {"concepts": len(keep), "edges": n_edges, "generator": gen.name,
            "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens}}
