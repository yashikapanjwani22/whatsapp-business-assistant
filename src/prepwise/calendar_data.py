"""India holiday and festival calendar (FR-7 features, reason text).

Source: the ``holidays`` package (python-holidays, MIT), country India, categories
``public`` (gazetted, nationwide) and ``optional`` (restricted holidays); see S40 in
research/sources.csv. Lunar-calendar dates come from the package's tables. State-level
holidays are not included: a known gap, and why owners can always override.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

import holidays
import psycopg

# Festivals that plausibly move bakery / sweet-shop demand (gifting, home visits, fasting
# breaks). Matched case-insensitively against holiday names. A judgement call, kept short
# and explicit so it can be reviewed and changed.
FESTIVAL_KEYWORDS = (
    "diwali",
    "deepavali",
    "holi",
    "holika dahan",
    "raksha bandhan",
    "bhai duj",
    "govardhan",
    "dussehra",
    "ganesh chaturthi",
    "janmashtami",
    "id-ul-fitr",
    "id-ul-zuha",
    "christmas",
    "new year",
    "onam",
    "pongal",
    "makar sankranti",
    "gudi padwa",
    "ugadi",
    "vaisakhi",
    "karwa chouth",
    "chhath",
    "easter",
)


@dataclass(frozen=True)
class CalendarDay:
    date: dt.date
    is_holiday: bool
    holiday_name: str | None
    festival_flag: bool


FESTIVAL_RE = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in FESTIVAL_KEYWORDS) + r")\b")


def _is_festival(name: str) -> bool:
    return FESTIVAL_RE.search(name.lower()) is not None


def build_calendar(start: dt.date, end: dt.date) -> list[CalendarDay]:
    """One row per date in [start, end]; holiday names joined with '; '."""
    if end < start:
        raise ValueError("end must not be before start")
    years = range(start.year, end.year + 1)
    public = holidays.country_holidays("IN", years=years, categories=("public",))
    optional = holidays.country_holidays("IN", years=years, categories=("optional",))
    days: list[CalendarDay] = []
    day = start
    while day <= end:
        names = [n for source in (public, optional) for n in source.get_list(day)]
        names = list(dict.fromkeys(names))  # dedupe, keep order
        festival = any(_is_festival(n) for n in names)
        is_holiday = day in public
        days.append(
            CalendarDay(
                date=day,
                is_holiday=is_holiday,
                holiday_name="; ".join(names) if (is_holiday or festival) and names else None,
                festival_flag=festival,
            )
        )
        day += dt.timedelta(days=1)
    return days


def upsert_calendar(conn: psycopg.Connection, days: list[CalendarDay]) -> int:
    """Insert or update calendar rows; returns the number of rows written."""
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """insert into calendar (date, is_holiday, holiday_name, festival_flag)
               values (%s, %s, %s, %s)
               on conflict (date) do update set
                   is_holiday = excluded.is_holiday,
                   holiday_name = excluded.holiday_name,
                   festival_flag = excluded.festival_flag""",
            [(d.date, d.is_holiday, d.holiday_name, d.festival_flag) for d in days],
        )
    return len(days)
