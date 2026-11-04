"""Time helpers. Everything is stored in UTC and presented in Asia/Hong_Kong."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

HKT = ZoneInfo("Asia/Hong_Kong")

_frozen: datetime | None = None


def utcnow() -> datetime:
    return _frozen if _frozen is not None else datetime.now(UTC)


@contextmanager
def frozen_time(moment: datetime) -> Iterator[None]:
    """Pin ``utcnow()`` (tests, historical backfill and demo seeding only)."""
    global _frozen
    previous = _frozen
    _frozen = moment.astimezone(UTC)
    try:
        yield
    finally:
        _frozen = previous


def to_hkt(value: datetime) -> datetime:
    return value.astimezone(HKT)


def parse_github_time(value: str | None) -> datetime | None:
    """Parse GitHub ISO-8601 timestamps (``2026-11-03T02:15:09Z``)."""
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
