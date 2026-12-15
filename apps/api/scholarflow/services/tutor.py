"""Tutor orchestration: retrieve -> generate (streamed) -> verify -> persist."""
from __future__ import annotations

import time
import uuid
from collections.abc import Iterator

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.logging import get_logger
from ..db.models import Conversation, Course, Message
from ..providers.llm import Usage
from .generation import get_generator
from .rag import citation_payload, rewrite_query, verify_answer
from .retrieval import course_has_ready_documents, hybrid_search

log = get_logger()


def tutor_stream(db: Session, *, user_id: uuid.UUID, course: Course, question: str, mode: str,
                 conversation_id: uuid.UUID | None, document_ids: list[uuid.UUID] | None) -> Iterator[dict]:
    t0 = time.perf_counter()
    conv = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id,
                                                Conversation.course_id == course.id)) if conversation_id else None
    if conv is None:
        conv = Conversation(user_id=user_id, course_id=course.id, title=question.strip()[:60] or "New conversation")
        db.add(conv)
        db.flush()
    prior = list(db.scalars(select(Message).where(Message.conversation_id == conv.id)
                            .order_by(Message.created_at.desc()).limit(8)))[::-1]
    history = [{"role": m.role, "content": m.content} for m in prior]
    db.add(Message(user_id=user_id, conversation_id=conv.id, role="user", content=question, mode=mode))
    db.commit()

    gen = get_generator()
    usage = Usage()
    retrieval_query = rewrite_query(question, history)
    t_ret = time.perf_counter()
    if course_has_ready_documents(db, user_id, course.id):
        res = hybrid_search(db, user_id=user_id, course_id=course.id, query=retrieval_query, document_ids=document_ids)
    else:
        from .retrieval import RetrievalResult
        res = RetrievalResult([], False, 0.0, 0.0, {"reason": "no_ready_documents"})
    retrieval_ms = (time.perf_counter() - t_ret) * 1000
    hits = res.hits if res.supported or gen.generative else []
    yield {"event": "meta", "data": {"conversation_id": str(conv.id), "supported": res.supported,
                                     "generator": gen.name, "generative": gen.generative,
                                     "sources": citation_payload(hits), "retrieval_ms": round(retrieval_ms, 1),
                                     "no_documents": res.debug.get("reason") == "no_ready_documents"}}
    parts: list[str] = []
    t_gen = time.perf_counter()
    first_token_ms = None
    interrupted = True
    try:
        if res.debug.get("reason") == "no_ready_documents":
            msg = "This course has no processed documents yet. Upload a PDF or text file and wait for indexing to finish."
            parts.append(msg)
            yield {"event": "token", "data": msg}
        else:
            for tok in gen.stream_answer(question=question, mode=mode, hits=hits, history=history,
                                         supported=res.supported, usage=usage):
                if first_token_ms is None:
                    first_token_ms = (time.perf_counter() - t_gen) * 1000
                parts.append(tok)
                yield {"event": "token", "data": tok}
        if not parts:
            parts.append("_(The model returned an empty response. Please retry.)_")
            yield {"event": "token", "data": parts[0]}
        interrupted = False
    except GeneratorExit:
        raise
    except Exception as e:
        log.error("tutor.generation_failed", error=str(e))
        yield {"event": "error", "data": {"message": getattr(e, "message", "The AI provider failed. Please retry.")}}
        parts.append("\n\n_[generation failed]_")
    finally:
        raw = "".join(parts)
        if raw:
            ver = verify_answer(raw, hits, abstained=not gen.generative and not res.supported)
            cites = citation_payload(hits, ver.used)
            total_ms = (time.perf_counter() - t0) * 1000
            meta = {"generator": gen.name, "retrieval_ms": round(retrieval_ms, 1),
                    "first_token_ms": round(first_token_ms, 1) if first_token_ms else None,
                    "total_ms": round(total_ms, 1), "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens, "supported": res.supported, "mode": mode,
                    "interrupted": interrupted, "grounding": ver.summary(),
                    "retrieval": {"best_cosine": round(res.best_cosine, 3), "query_coverage": round(res.query_coverage, 3)}}
            db.add(Message(user_id=user_id, conversation_id=conv.id, role="assistant", content=ver.text, mode=mode,
                           citations=cites, meta=meta))
            db.commit()
            if not interrupted:
                log.info("tutor.answer", course_id=str(course.id), **{k: meta[k] for k in ("total_ms", "retrieval_ms", "input_tokens", "output_tokens")})
    if not interrupted:
        yield {"event": "done", "data": {"text": ver.text, "citations": cites, "grounding": ver.summary(),
                                         "meta": meta, "conversation_id": str(conv.id)}}
