"""Document processing pipeline: extract -> clean -> chunk -> embed -> store. Runs in a worker (Celery) or a thread."""
from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete

from ..core.config import get_settings
from ..core.errors import AppError
from ..core.logging import get_logger
from ..db.models import Chunk, Document
from ..db.session import SessionLocal
from ..providers.embeddings import get_embedder
from .chunking import chunk_pages
from .extraction import detect_kind, extract_pdf, extract_text
from .storage import get_storage
from .textutil import injection_score

log = get_logger()


def _update(db, doc: Document, **fields) -> None:
    for k, v in fields.items():
        setattr(doc, k, v)
    db.commit()


def process_document(document_id: str | uuid.UUID) -> None:
    s = get_settings()
    db = SessionLocal()
    t0 = time.perf_counter()
    try:
        doc = db.get(Document, uuid.UUID(str(document_id)))
        if doc is None:
            log.warning("ingest.missing_document", document_id=str(document_id))
            return
        bound = log.bind(document_id=str(doc.id), filename=doc.filename)
        db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
        _update(db, doc, status="processing", stage="extracting", progress=5, error=None)

        data = get_storage().get(doc.storage_key)
        kind = detect_kind(doc.filename, data)
        t = time.perf_counter()
        pages = extract_pdf(data, s.max_pdf_pages) if kind == "pdf" else extract_text(data)
        extract_ms = (time.perf_counter() - t) * 1000
        _update(db, doc, stage="chunking", progress=30, page_count=len(pages),
                page_kind="page" if kind == "pdf" else "section")

        t = time.perf_counter()
        drafts = chunk_pages(pages, target=s.chunk_target_tokens, max_tokens=s.chunk_max_tokens,
                             overlap=s.chunk_overlap_tokens)
        chunk_ms = (time.perf_counter() - t) * 1000
        if not drafts:
            raise AppError("No text chunks could be produced from this document.", code="extraction_failed")
        _update(db, doc, stage="embedding", progress=45)

        embedder = get_embedder()
        t = time.perf_counter()
        batch = 32
        for i in range(0, len(drafts), batch):
            part = drafts[i : i + batch]
            vecs = embedder.embed([f"{c.section}\n{c.text}" if c.section else c.text for c in part])  # heading gives context
            db.add_all([
                Chunk(user_id=doc.user_id, course_id=doc.course_id, document_id=doc.id, chunk_index=c.index,
                      page=c.page, section=c.section, text=c.text, token_count=c.tokens,
                      injection_score=injection_score(c.text), embedding=v)
                for c, v in zip(part, vecs, strict=True)
            ])
            doc.progress = 45 + int(50 * min(1.0, (i + batch) / len(drafts)))
            db.commit()
        embed_ms = (time.perf_counter() - t) * 1000

        total_ms = (time.perf_counter() - t0) * 1000
        flagged = sum(1 for c in drafts if injection_score(c.text) >= 0.5)
        _update(db, doc, status="ready", stage="done", progress=100, chunk_count=len(drafts),
                processed_at=datetime.now(UTC),
                stats={"extract_ms": round(extract_ms, 1), "chunk_ms": round(chunk_ms, 1),
                       "embed_ms": round(embed_ms, 1), "total_ms": round(total_ms, 1),
                       "chars": sum(len(p.text) for p in pages), "tokens": sum(c.tokens for c in drafts),
                       "embedder": embedder.name, "flagged_chunks": flagged})
        bound.info("ingest.done", pages=len(pages), chunks=len(drafts), total_ms=round(total_ms))
    except Exception as e:
        db.rollback()
        doc = db.get(Document, uuid.UUID(str(document_id)))
        if doc is not None:
            msg = e.message if isinstance(e, AppError) else "Processing failed due to an internal error. Try re-uploading."
            _update(db, doc, status="failed", stage="done", error=msg[:1000])
        log.error("ingest.failed", document_id=str(document_id), error=str(e), exc_info=not isinstance(e, AppError))
    finally:
        db.close()
