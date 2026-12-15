"""FastAPI dependencies: DB session, authenticated user, ownership-checked loaders, rate limits."""
from __future__ import annotations

import uuid
from typing import TypeVar

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .core import ratelimit
from .core.config import get_settings
from .core.errors import NotFound, Unauthorized
from .core.security import decode_token
from .db.models import Course, User
from .db.session import get_db

T = TypeVar("T")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise Unauthorized("Missing bearer token")
    claims = decode_token(header[7:].strip())
    try:
        uid = uuid.UUID(claims["sub"])
    except (ValueError, KeyError) as e:
        raise Unauthorized("Invalid token subject") from e
    user = db.get(User, uid)
    if user is None:
        if get_settings().auth_mode == "supabase":  # first request from a Supabase-managed user: provision a row
            email = claims.get("email") or f"{uid}@users.invalid"
            meta = claims.get("user_metadata") or {}
            user = User(id=uid, email=email, display_name=meta.get("full_name") or meta.get("name"))
            db.add(user)
            db.commit()
        else:
            raise Unauthorized("Unknown user")
    request.state.user_id = str(user.id)
    ratelimit.check("api", str(user.id), get_settings().rate_limit_default_per_min)
    return user


def rl_ai(user: User = Depends(current_user)) -> User:
    ratelimit.check("ai", str(user.id), get_settings().rate_limit_ai_per_min)
    return user


def rl_upload(user: User = Depends(current_user)) -> User:
    ratelimit.check("upload", str(user.id), get_settings().rate_limit_upload_per_min)
    return user


def owned(db: Session, model: type[T], obj_id: uuid.UUID, user: User) -> T:
    """Load a row only if it belongs to `user`; otherwise 404 (never reveal existence of other users' data)."""
    obj = db.scalar(select(model).where(model.id == obj_id, model.user_id == user.id))  # type: ignore[attr-defined,arg-type]
    if obj is None:
        raise NotFound(f"{model.__name__} not found")  # type: ignore[attr-defined]
    return obj


def owned_course(course_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Course:
    return owned(db, Course, course_id, user)
