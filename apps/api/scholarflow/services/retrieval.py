"""Hybrid retrieval: pgvector cosine similarity + Postgres full-text search, fused with Reciprocal Rank Fusion.

RRF score(d) = sum over rankers r of 1 / (k + rank_r(d)),  k = 60.
RRF needs no score calibration between the dense and lexical rankers, which makes it robust."""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..db.models import Chunk, Document
from ..providers.embeddings import get_embedder
from .textutil import stem, tokenize

RRF_K = 60


@dataclass
class Hit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    page: int
    page_kind: str
    section: str | None
    text: str
    score: float  # fused RRF score
    cosine: float | None = None
    fts_rank: float | None = None
    injection_score: float = 0.0


@dataclass
class RetrievalResult:
    hits: list[Hit]
    supported: bool  # is there enough evidence in the materials to answer?
    query_coverage: float  # fraction of query content stems found in the best hit
    best_cosine: float
    debug: dict = field(default_factory=dict)


def _tsquery(query: str) -> str | None:
    terms = sorted({t for t in tokenize(query) if re.fullmatch(r"[a-z0-9]+", t) and len(t) > 1})
    return " | ".join(terms) if terms else None


def hybrid_search(db: Session, *, user_id: uuid.UUID, course_id: uuid.UUID, query: str, k: int | None = None,
                  document_ids: list[uuid.UUID] | None = None, candidates: int | None = None,
                  mode: str = "hybrid") -> RetrievalResult:
    s = get_settings()
    k = k or s.rag_top_k
    n = candidates or s.rag_candidates
    qvec = get_embedder().embed([query])[0]

    base_filters = [Chunk.user_id == user_id, Chunk.course_id == course_id, Document.status == "ready"]
    if document_ids:
        base_filters.append(Chunk.document_id.in_(document_ids))

    dist = Chunk.embedding.cosine_distance(qvec)
    dense = [] if mode == "lexical" else db.execute(
        select(Chunk.id, (1 - dist).label("cos")).join(Document, Document.id == Chunk.document_id)
        .where(*base_filters).order_by(dist).limit(n)
    ).all()

    lexical: list[tuple[uuid.UUID, float]] = []
    tsq = _tsquery(query)
    if tsq and mode != "dense":
        q = func.to_tsquery("english", tsq)
        rank = func.ts_rank_cd(Chunk.tsv, q)
        lexical = [(r[0], float(r[1])) for r in db.execute(
            select(Chunk.id, rank.label("r")).join(Document, Document.id == Chunk.document_id)
            .where(*base_filters, Chunk.tsv.op("@@")(q)).order_by(rank.desc()).limit(n)
        ).all()]

    cos = {r[0]: float(r[1]) for r in dense}
    fts = dict(lexical)
    fused: dict[uuid.UUID, float] = {}
    for rank_i, (cid, _) in enumerate(dense):
        fused[cid] = fused.get(cid, 0) + 1.0 / (RRF_K + rank_i + 1)
    for rank_i, (cid, _) in enumerate(lexical):
        fused[cid] = fused.get(cid, 0) + 1.0 / (RRF_K + rank_i + 1)
    top_ids = sorted(fused, key=lambda c: fused[c], reverse=True)[:k]
    if not top_ids:
        return RetrievalResult([], False, 0.0, 0.0, {"dense": 0, "lexical": 0})

    rows = {c.id: (c, d) for c, d in db.execute(
        select(Chunk, Document).join(Document, Document.id == Chunk.document_id).where(Chunk.id.in_(top_ids))).all()}
    hits = [Hit(chunk_id=cid, document_id=rows[cid][1].id, filename=rows[cid][1].filename,
                page=rows[cid][0].page, page_kind=rows[cid][1].page_kind, section=rows[cid][0].section,
                text=rows[cid][0].text, score=fused[cid], cosine=cos.get(cid), fts_rank=fts.get(cid),
                injection_score=rows[cid][0].injection_score) for cid in top_ids]

    q_stems = {stem(t) for t in tokenize(query)}
    best_cov = 0.0
    for h in hits:
        h_stems = {stem(t) for t in tokenize(f"{h.section or ''} {h.text}")}
        if q_stems:
            best_cov = max(best_cov, len(q_stems & h_stems) / len(q_stems))
    best_cos = max(cos.values(), default=0.0)
    # Explainable gate: enough of the question's terms occur in some retrieved chunk, or semantic similarity is high.
    supported = best_cov >= 0.5 or best_cos >= max(s.rag_min_cosine, 0.35) or (best_cov >= 0.34 and best_cos >= s.rag_min_cosine)
    return RetrievalResult(hits, supported, best_cov, best_cos,
                           {"dense": len(dense), "lexical": len(lexical), "k": k})


def course_has_ready_documents(db: Session, user_id: uuid.UUID, course_id: uuid.UUID) -> bool:
    n = db.scalar(select(func.count()).select_from(Document).where(
        Document.user_id == user_id, Document.course_id == course_id, Document.status == "ready"))
    return (n or 0) > 0



