"""Fixed-window rate limiter. Redis-backed when REDIS_URL is set (shared across workers), else in-process."""
from __future__ import annotations

import threading
import time
from collections import defaultdict

from .config import get_settings
from .errors import RateLimited
from .logging import get_logger

log = get_logger()
_lock = threading.Lock()
_mem: dict[str, tuple[int, int]] = defaultdict(lambda: (0, 0))
_redis = None


def _get_redis():
    global _redis
    s = get_settings()
    if not s.redis_url:
        return None
    if _redis is None:
        import redis

        _redis = redis.Redis.from_url(s.redis_url, socket_timeout=0.5, socket_connect_timeout=0.5)
    return _redis


def reset_memory() -> None:
    with _lock:
        _mem.clear()


def check(bucket: str, subject: str, limit: int, window_s: int = 60) -> None:
    """Raise RateLimited when `subject` exceeded `limit` hits for `bucket` in the current window."""
    if limit <= 0:
        return
    window = int(time.time()) // window_s
    key = f"rl:{bucket}:{subject}:{window}"
    r = _get_redis()
    count = None
    if r is not None:
        try:
            pipe = r.pipeline()
            pipe.incr(key)
            pipe.expire(key, window_s + 5)
            count = int(pipe.execute()[0])
        except Exception as e:  # fail open to in-memory limiter; never take the API down
            log.warning("ratelimit.redis_unavailable", error=str(e))
    if count is None:
        with _lock:
            w, c = _mem[key]
            count = c + 1
            _mem[key] = (window, count)
            if len(_mem) > 20000:  # opportunistic cleanup
                for k in [k for k, (w2, _) in _mem.items() if w2 != window][:10000]:
                    _mem.pop(k, None)
    if count > limit:
        retry = window_s - int(time.time()) % window_s
        raise RateLimited(f"Rate limit exceeded for {bucket}. Try again in {retry}s.", details={"retry_after": retry})
