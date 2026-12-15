"""Authentication: local (dev/demo) tokens and Supabase JWT verification, password hashing."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
import uuid
from functools import lru_cache
from typing import Any

import jwt
from jwt import PyJWKClient

from .config import get_settings
from .errors import Unauthorized

# ---------- passwords (scrypt, stdlib only) ----------
_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or not stored.startswith("scrypt$"):
        return False
    _, salt_b64, dk_b64 = stored.split("$")
    salt, expected = base64.b64decode(salt_b64), base64.b64decode(dk_b64)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=len(expected))
    return hmac.compare_digest(dk, expected)


# ---------- tokens ----------
def create_local_token(user_id: uuid.UUID, email: str) -> str:
    s = get_settings()
    now = int(time.time())
    payload = {"sub": str(user_id), "email": email, "iat": now, "exp": now + s.jwt_ttl_minutes * 60,
               "aud": "scholarflow", "iss": "scholarflow-local"}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


@lru_cache
def _jwks_client(url: str) -> PyJWKClient:
    return PyJWKClient(url, cache_keys=True, lifespan=3600)


def decode_token(token: str) -> dict[str, Any]:
    """Verify a bearer token and return its claims. Raises Unauthorized on any failure."""
    s = get_settings()
    try:
        if s.auth_mode == "local":
            return jwt.decode(token, s.jwt_secret, algorithms=["HS256"], audience="scholarflow",
                              issuer="scholarflow-local", options={"require": ["exp", "sub"]})
        # Supabase: audience is "authenticated"
        if s.supabase_jwt_secret:
            return jwt.decode(token, s.supabase_jwt_secret, algorithms=["HS256"], audience="authenticated",
                              options={"require": ["exp", "sub"]})
        assert s.supabase_url
        jwks = f"{s.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        key = _jwks_client(jwks).get_signing_key_from_jwt(token).key
        return jwt.decode(token, key, algorithms=["ES256", "RS256"], audience="authenticated",
                          options={"require": ["exp", "sub"]})
    except jwt.PyJWTError as e:
        raise Unauthorized("Invalid or expired token") from e
