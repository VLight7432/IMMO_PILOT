from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request

from .config import settings

_lock = Lock()
_attempts: dict[str, deque[float]] = defaultdict(deque)


def enforce_rate_limit(request: Request, bucket: str, limit: int, window_seconds: int = 60) -> None:
    if settings.app_env.lower() in {"development", "dev", "test"}:
        return
    client = request.client.host if request.client else "unknown"
    key = f"{bucket}:{client}"
    now = monotonic()
    with _lock:
        attempts = _attempts[key]
        while attempts and now - attempts[0] >= window_seconds:
            attempts.popleft()
        if len(attempts) >= limit:
            raise HTTPException(429, "Trop de tentatives. Réessayez plus tard.")
        attempts.append(now)
