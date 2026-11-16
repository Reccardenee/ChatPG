from datetime import datetime, timezone
from typing import Optional


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso_utc(value: Optional[datetime]) -> Optional[str]:
    """Serialize a datetime as ISO-8601 with an explicit UTC offset.

    SQLite drops tzinfo on round-trip, so naive values read back from the
    database are UTC by construction and must be labelled as such; otherwise
    browsers parse them as local time.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()
