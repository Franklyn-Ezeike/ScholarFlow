from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import ratelimit
from ..core.config import get_settings
from ..core.errors import AppError, Forbidden, Unauthorized
from ..core.security import create_local_token, hash_password, verify_password
from ..db.models import User
from ..db.session import get_db
from ..deps import current_user
from ..schemas import LoginIn, PublicConfig, RegisterIn, TokenOut, UserOut

router = APIRouter(tags=["auth"])


def _token(user: User) -> TokenOut:
    return TokenOut(access_token=create_local_token(user.id, user.email), user=UserOut.model_validate(user))


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.get("/config", response_model=PublicConfig)
def public_config():
    import os

    s = get_settings()
    return PublicConfig(auth_mode=s.auth_mode, demo_mode=s.demo_mode, supabase_url=s.supabase_url,
                        supabase_anon_key=os.environ.get("SUPABASE_ANON_KEY"),  # public by design
                        llm_provider=s.llm_provider, generative=s.llm_provider != "heuristic",
                        embedding_provider=s.embedding_provider, max_upload_mb=s.max_upload_mb,
                        allow_registration=s.allow_registration)


@router.post("/auth/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    s = get_settings()
    if s.auth_mode != "local":
        raise Forbidden("Registration is handled by Supabase Auth in this deployment.")
    if not s.allow_registration:
        raise Forbidden("Registration is disabled.")
    ratelimit.check("auth", _client_ip(request), 10)
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise AppError("An account with this email already exists.", code="email_taken", status_code=409)
    user = User(email=email, display_name=body.display_name, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return _token(user)


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    if get_settings().auth_mode != "local":
        raise Forbidden("Sign in through Supabase Auth.")
    ratelimit.check("auth", _client_ip(request), 10)
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise Unauthorized("Incorrect email or password")
    return _token(user)


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


