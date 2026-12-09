"""Which day's list is current. Shared by the nightly run and the owner view, and kept
free of heavy imports so the web app starts fast."""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

# Before this local hour the 05:00 catch-up makes *today's* list; from it on, tomorrow's.
CATCH_UP_BEFORE_HOUR = 12


def target_date_for(now: dt.datetime, timezone: str) -> dt.date:
    local = now.astimezone(ZoneInfo(timezone))
    if local.hour < CATCH_UP_BEFORE_HOUR:
        return local.date()
    return local.date() + dt.timedelta(days=1)
