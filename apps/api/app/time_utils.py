from datetime import datetime, timezone


def utcnow() -> datetime:
    """Return the current UTC time as a naive value for legacy DB columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
