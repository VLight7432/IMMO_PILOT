from datetime import datetime, timezone


def utcnow() -> datetime:
    """Return the current UTC time as a naive value for legacy DB columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def utc_naive(value: datetime) -> datetime:
    """Normalize naive and timezone-aware datetimes to naive UTC."""
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)
