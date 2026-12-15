from __future__ import annotations

import json
import uuid
from collections.abc import Iterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Conversation, Course, Message, User
from ..db.session import SessionLocal, get_db
from ..deps import current_user, owned, owned_course, rl_ai
from ..schemas import ConversationDetail, ConversationOut, MessageOut, TutorIn
from ..services.tutor import tutor_stream

router = APIRouter(tags=["tutor"])


def _sse(ev: dict) -> str:
    return f"event: {ev['event']}\ndata: {json.dumps(ev['data'], ensure_ascii=False)}\n\n"


@router.post("/courses/{course_id}/tutor/stream")
def stream(body: TutorIn, c: Course = Depends(owned_course), user: User = Depends(rl_ai)):
    """Server-Sent Events: `meta` (sources) -> `token`* -> `done` (verified text + citations + grounding report)."""
    user_id, course_id = user.id, c.id

    def gen() -> Iterator[str]:
        db = SessionLocal()  # own session: the request-scoped one may be closed before streaming finishes
        try:
            course = db.get(Course, course_id)
            if course is None:
                return
            for ev in tutor_stream(db, user_id=user_id, course=course, question=body.message, mode=body.mode,
                                   conversation_id=body.conversation_id, document_ids=body.document_ids):
                yield _sse(ev)
        finally:
            db.close()

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/courses/{course_id}/conversations", response_model=list[ConversationOut])
def list_conversations(c: Course = Depends(owned_course), user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Conversation).where(Conversation.course_id == c.id, Conversation.user_id == user.id)
                      .order_by(Conversation.updated_at.desc()).limit(100)).all()


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    conv = owned(db, Conversation, conversation_id, user)
    msgs = db.scalars(select(Message).where(Message.conversation_id == conv.id).order_by(Message.created_at)).all()
    return ConversationDetail(**ConversationOut.model_validate(conv).model_dump(),
                              messages=[MessageOut.model_validate(m) for m in msgs])


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(owned(db, Conversation, conversation_id, user))
    db.commit()
