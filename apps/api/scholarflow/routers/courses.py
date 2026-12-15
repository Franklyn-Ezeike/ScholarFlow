from __future__ import annotations

import hashlib
import re
import uuid

from fastapi import APIRouter, Depends, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.errors import Conflict, TooLarge, UnsupportedMedia
from ..core.logging import get_logger
from ..db.models import Chunk, Course, Document, User
from ..db.session import get_db
from ..deps import current_user, owned, owned_course, rl_ai, rl_upload
from ..schemas import (
    ChunkContext,
    ChunkOut,
    CourseIn,
    CourseOut,
    CoursePatch,
    CourseStats,
    DocumentOut,
    SearchHit,
    SearchIn,
    SearchOut,
)
from ..services.extraction import ExtractionError, detect_kind
from ..services.learning import course_stats
from ..services.retrieval import hybrid_search
from ..services.storage import get_storage
from ..services.tasks import enqueue_process_document

router = APIRouter(tags=["courses"])
log = get_logger()


def _course_out(db: Session, user: User, c: Course) -> CourseOut:
    out = CourseOut.model_validate(c)
    out.stats = CourseStats(**course_stats(db, user.id, c.id))
    return out


@router.get("/courses", response_model=list[CourseOut])
def list_courses(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Course).where(Course.user_id == user.id).order_by(Course.created_at.desc())).all()
    return [_course_out(db, user, c) for c in rows]


@router.post("/courses", response_model=CourseOut, status_code=201)
def create_course(body: CourseIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = Course(user_id=user.id, **body.model_dump())
    db.add(c)
    db.commit()
    return _course_out(db, user, c)


@router.get("/courses/{course_id}", response_model=CourseOut)
def get_course(c: Course = Depends(owned_course), user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _course_out(db, user, c)


@router.patch("/courses/{course_id}", response_model=CourseOut)
def patch_course(body: CoursePatch, c: Course = Depends(owned_course), user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    return _course_out(db, user, c)


@router.delete("/courses/{course_id}", status_code=204)
def delete_course(c: Course = Depends(owned_course), db: Session = Depends(get_db)):
    storage = get_storage()
    for d in db.scalars(select(Document).where(Document.course_id == c.id)):
        try:
            storage.delete(d.storage_key)
        except Exception as e:  # file cleanup is best-effort; DB rows are the source of truth
            log.warning("storage.delete_failed", key=d.storage_key, error=str(e))
    db.delete(c)
    db.commit()


# ------------------------------------------------------------------ documents
def safe_filename(name: str) -> str:
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^\w.\- ()]", "_", name, flags=re.UNICODE).strip(" .")
    return (name or "document")[:200]


@router.get("/courses/{course_id}/documents", response_model=list[DocumentOut])
def list_documents(c: Course = Depends(owned_course), db: Session = Depends(get_db)):
    return db.scalars(select(Document).where(Document.course_id == c.id).order_by(Document.created_at.desc())).all()


@router.post("/courses/{course_id}/documents", response_model=DocumentOut, status_code=202)
async def upload_document(file: UploadFile, c: Course = Depends(owned_course), user: User = Depends(rl_upload),
                          db: Session = Depends(get_db)):
    s = get_settings()
    filename = safe_filename(file.filename or "document")
    buf = bytearray()
    while chunk := await file.read(1024 * 1024):
        buf.extend(chunk)
        if len(buf) > s.max_upload_bytes:
            raise TooLarge(f"File exceeds the {s.max_upload_mb} MB upload limit.")
    data = bytes(buf)
    if not data:
        raise UnsupportedMedia("The uploaded file is empty.")
    try:
        kind = detect_kind(filename, data)
    except ExtractionError as e:
        raise UnsupportedMedia(e.message) from e
    sha = hashlib.sha256(data).hexdigest()
    dup = db.scalar(select(Document).where(Document.course_id == c.id, Document.sha256 == sha))
    if dup:
        raise Conflict(f"This file was already uploaded as “{dup.filename}”.", details={"document_id": str(dup.id)})
    doc_id = uuid.uuid4()
    key = f"{user.id}/{c.id}/{doc_id}/{filename}"
    get_storage().put(key, data, "application/pdf" if kind == "pdf" else "text/plain")
    doc = Document(id=doc_id, user_id=user.id, course_id=c.id, filename=filename, sha256=sha, storage_key=key,
                   content_type="application/pdf" if kind == "pdf" else "text/plain", size_bytes=len(data),
                   page_kind="page" if kind == "pdf" else "section")
    db.add(doc)
    db.commit()
    enqueue_process_document(str(doc.id))
    db.refresh(doc)
    return doc


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(document_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return owned(db, Document, document_id, user)


@router.post("/documents/{document_id}/reprocess", response_model=DocumentOut, status_code=202)
def reprocess_document(document_id: uuid.UUID, user: User = Depends(rl_upload), db: Session = Depends(get_db)):
    doc = owned(db, Document, document_id, user)
    doc.status, doc.stage, doc.progress, doc.error = "queued", "queued", 0, None
    db.commit()
    enqueue_process_document(str(doc.id))
    db.refresh(doc)
    return doc


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = owned(db, Document, document_id, user)
    try:
        get_storage().delete(doc.storage_key)
    except Exception as e:
        log.warning("storage.delete_failed", key=doc.storage_key, error=str(e))
    db.delete(doc)
    db.commit()


@router.get("/chunks/{chunk_id}", response_model=ChunkContext)
def get_chunk(chunk_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Resolve a citation: returns the exact stored passage plus its neighbours so the user can verify it."""
    ch = owned(db, Chunk, chunk_id, user)
    doc = db.get(Document, ch.document_id)
    assert doc is not None  # FK guarantees it
    sib = {c.chunk_index: c for c in db.scalars(select(Chunk).where(
        Chunk.document_id == ch.document_id, Chunk.chunk_index.in_([ch.chunk_index - 1, ch.chunk_index + 1])))}
    return ChunkContext(chunk=ChunkOut.model_validate(ch), filename=doc.filename, page_kind=doc.page_kind,
                        previous=ChunkOut.model_validate(sib[ch.chunk_index - 1]) if ch.chunk_index - 1 in sib else None,
                        next=ChunkOut.model_validate(sib[ch.chunk_index + 1]) if ch.chunk_index + 1 in sib else None)


@router.post("/courses/{course_id}/search", response_model=SearchOut)
def search(body: SearchIn, c: Course = Depends(owned_course), user: User = Depends(rl_ai), db: Session = Depends(get_db)):
    res = hybrid_search(db, user_id=user.id, course_id=c.id, query=body.query, k=body.k, document_ids=body.document_ids)
    return SearchOut(hits=[SearchHit(chunk_id=h.chunk_id, document_id=h.document_id, filename=h.filename, page=h.page,
                                     page_kind=h.page_kind, section=h.section, text=h.text, score=h.score,
                                     cosine=h.cosine, fts_rank=h.fts_rank) for h in res.hits],
                     supported=res.supported, query_coverage=res.query_coverage, best_cosine=res.best_cosine)
