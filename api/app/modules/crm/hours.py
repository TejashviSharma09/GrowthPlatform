"""Synthetic branch schedule: Mon–Sat, 10:00–19:00 Asia/Kolkata."""

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Asia/Kolkata")
OPEN = time(10)
CLOSE = time(19)


def next_open(now: datetime) -> datetime:
    if now.tzinfo is None:
        raise ValueError("Timezone-aware time required")
    local = now.astimezone(ZONE)
    while True:
        start = datetime.combine(local.date(), OPEN, ZONE)
        end = datetime.combine(local.date(), CLOSE, ZONE)
        if local.weekday() != 6 and local < end:
            return max(start, local)
        local = datetime.combine(local.date() + timedelta(days=1), OPEN, ZONE)


def business_due(now: datetime) -> datetime:
    """One hour of open time, preserving partial hours across closing."""
    remaining = timedelta(hours=1)
    cursor = next_open(now)
    while True:
        end = datetime.combine(cursor.date(), CLOSE, ZONE)
        available = end - cursor
        if available >= remaining:
            return (cursor + remaining).astimezone(UTC)
        remaining -= available
        cursor = next_open(end)


def contact_label(now: datetime) -> str:
    next_time = next_open(now)
    if next_time == now.astimezone(ZONE):
        return "Open now · demo hours 10 AM–7 PM IST"
    return f"Closed · next contact {next_time:%a %d %b, %H:%M} IST"
