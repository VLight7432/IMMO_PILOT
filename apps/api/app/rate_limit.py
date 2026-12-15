from datetime import datetime, timedelta
from threading import Lock
from time import monotonic
import logging

from fastapi import HTTPException, Request
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy import select

from .config import settings
from .database import SessionLocal
from .models import AuthRateLimitBucket
from .time_utils import utcnow

logger = logging.getLogger(__name__)
_cleanup_lock = Lock()
_last_cleanup_at = 0.0


def _cleanup_stale_buckets(db, now: datetime) -> None:
    global _last_cleanup_at
    current_time = monotonic()
    with _cleanup_lock:
        if current_time - _last_cleanup_at < 300:
            return
        _last_cleanup_at = current_time
    try:
        db.query(AuthRateLimitBucket).filter(
            AuthRateLimitBucket.window_started_at < now - timedelta(days=1),
        ).delete(synchronize_session=False)
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        logger.warning("Rate-limit bucket cleanup failed: %s", type(error).__name__)


def _check_database_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    now = utcnow()
    db = SessionLocal()
    try:
        bucket = db.scalars(
            select(AuthRateLimitBucket)
            .where(AuthRateLimitBucket.key == key)
            .with_for_update()
        ).first()
        if bucket is None:
            try:
                bucket = AuthRateLimitBucket(
                    key=key,
                    window_started_at=now,
                    attempts=0,
                )
                db.add(bucket)
                db.flush()
            except IntegrityError:
                db.rollback()
                bucket = db.scalars(
                    select(AuthRateLimitBucket)
                    .where(AuthRateLimitBucket.key == key)
                    .with_for_update()
                ).first()
        if bucket is None:
            raise RuntimeError("Impossible de créer le compartiment de limitation.")
        if now - bucket.window_started_at >= timedelta(seconds=window_seconds):
            bucket.window_started_at = now
            bucket.attempts = 0
        if bucket.attempts >= limit:
            db.rollback()
            raise HTTPException(
                429,
                "Trop de tentatives. Réessayez plus tard.",
                headers={"Retry-After": str(window_seconds)},
            )
        bucket.attempts += 1
        db.commit()
        _cleanup_stale_buckets(db, now)
    except HTTPException:
        raise
    except (SQLAlchemyError, RuntimeError) as error:
        db.rollback()
        raise HTTPException(503, "Le service de limitation est temporairement indisponible.") from error
    finally:
        db.close()


def enforce_rate_limit(
    request: Request,
    bucket: str,
    limit: int,
    window_seconds: int = 60,
    subject: str | None = None,
) -> None:
    if settings.app_env.lower() in {"development", "dev", "test"}:
        return
    client = request.client.host if request.client else "unknown"
    normalized_subject = subject.strip().lower() if subject else ""
    key = f"{bucket}:{client}:{normalized_subject}" if normalized_subject else f"{bucket}:{client}"
    _check_database_rate_limit(key, limit, window_seconds)
