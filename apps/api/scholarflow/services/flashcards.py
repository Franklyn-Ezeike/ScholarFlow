"""Flashcard generation and review (SM-2 persistence)."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..db.models import Concept, ConceptSource, Flashcard, ReviewLog, utcnow
from ..providers.llm import Usage
from . import sm2
from .drafts import ConceptDraft
from .generation import get_generator
from .graph import build_graph, get_or_create_concept, load_passages
from .retrieval import Hit, hybrid_search
from .textutil import norm_concept_name, stems


def gather_material(db: Session, user_id: uuid.UUID, course_id: uuid.UUID, *, document_ids: list[uuid.UUID] | None,
                    topic: str | None, max_passages: int = 24) -> tuple[list[Hit], list[ConceptDraft], dict[str, Concept]]:
    """Select source passages + known concepts for generation; builds the graph lazily if the course has none."""
    if not db.scalar(select(func.count()).select_from(Concept).where(Concept.course_id == course_id)):
        build_graph(db, user_id, course_id)
    concepts = list(db.scalars(select(Concept).where(Concept.course_id == course_id).order_by(Concept.importance.desc())))
    if topic:
        res = hybrid_search(db, user_id=user_id, course_id=course_id, query=topic, k=10, document_ids=document_ids)
        passages = res.hits
        tstems = set(stems(topic))
        chunk_ids = {h.chunk_id for h in passages}
        linked = set(db.scalars(select(ConceptSource.concept_id).where(ConceptSource.chunk_id.in_(chunk_ids)))) if chunk_ids else set()
        chosen = [c for c in concepts if c.id in linked or (tstems & set(stems(c.name)))] or concepts[:8]
    else:
        passages_all = load_passages(db, user_id, course_id, document_ids)
        by_id = {h.chunk_id: h for h in passages_all}
        chosen = concepts[:max_passages]
        ordered: list[uuid.UUID] = []
        for c in chosen:
            for cid in db.scalars(select(ConceptSource.chunk_id).where(ConceptSource.concept_id == c.id).limit(2)):
                if cid in by_id and cid not in ordered:
                    ordered.append(cid)
        passages = [by_id[i] for i in ordered][:max_passages] or passages_all[:max_passages]
    if not passages:
        raise AppError("This course has no processed documents to generate from.", code="no_material")
    pos = {h.chunk_id: i + 1 for i, h in enumerate(passages)}
    drafts: list[ConceptDraft] = []
    for c in chosen:
        srcs = [pos[cid] for cid in db.scalars(select(ConceptSource.chunk_id).where(ConceptSource.concept_id == c.id)) if cid in pos]
        drafts.append(ConceptDraft(name=c.name, description=c.description, importance=c.importance, sources=sorted(srcs)))
    return passages, drafts, {norm_concept_name(c.name): c for c in concepts}


def source_ref(h: Hit | None) -> dict | None:
    if h is None:
        return None
    return {"document_id": str(h.document_id), "filename": h.filename, "page": h.page, "page_kind": h.page_kind,
            "chunk_id": str(h.chunk_id), "snippet": h.text[:240]}


def generate_cards(db: Session, user_id: uuid.UUID, course_id: uuid.UUID, *, count: int,
                   document_ids: list[uuid.UUID] | None, topic: str | None) -> tuple[list[Flashcard], dict]:
    passages, concepts, concept_map = gather_material(db, user_id, course_id, document_ids=document_ids, topic=topic)
    gen, usage = get_generator(), Usage()
    drafts = gen.cards(passages, concepts, count, usage, topic)
    existing = {c.strip().lower() for c in db.scalars(select(Flashcard.front).where(Flashcard.course_id == course_id))}
    created: list[Flashcard] = []
    for d in drafts:
        if d.front.strip().lower() in existing:
            continue
        existing.add(d.front.strip().lower())
        hit = passages[d.source - 1] if d.source else None
        concept = None
        if d.concept:
            concept = concept_map.get(norm_concept_name(d.concept)) or get_or_create_concept(db, user_id, course_id, d.concept)
        card = Flashcard(user_id=user_id, course_id=course_id, concept_id=concept.id if concept else None,
                         front=d.front.strip(), back=d.back.strip(), origin="generated", source=source_ref(hit))
        db.add(card)
        created.append(card)
    db.commit()
    return created, {"generator": gen.name, "requested": count, "created": len(created),
                     "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens}}


def apply_review(db: Session, card: Flashcard, quality: int, now: datetime | None = None) -> ReviewLog:
    now = now or utcnow()
    prev = sm2.CardState(card.repetitions, card.ease, card.interval_days, card.lapses)
    new = sm2.review(prev, quality)
    log = ReviewLog(user_id=card.user_id, course_id=card.course_id, flashcard_id=card.id, concept_id=card.concept_id,
                    quality=quality, prev_interval=prev.interval_days, new_interval=new.interval_days,
                    prev_ease=prev.ease, new_ease=new.ease, reviewed_at=now)
    card.repetitions, card.ease, card.interval_days, card.lapses = new.repetitions, new.ease, new.interval_days, new.lapses
    card.due_at, card.last_reviewed_at = sm2.due_date(now, new), now
    db.add(log)
    db.commit()
    return log



