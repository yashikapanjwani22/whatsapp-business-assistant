"""Owner view data (FR-12, FR-13, FR-16, FR-18; US-8, US-11, US-13, US-22).

Every function runs inside one transaction as the ``prepwise_owner_view`` role with the
link token set (``db.as_owner``), so row-level security decides what is visible: a wrong
token sees nothing, and control-day recommendations stay hidden (blinding, D3). The app
never passes a business id; the token is the only key.
"""

from __future__ import annotations

import datetime as dt
import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal
from zoneinfo import ZoneInfo

import psycopg
from pydantic import BaseModel, Field, field_validator

from prepwise.db import as_owner
from prepwise.pipeline.dates import target_date_for

OverrideReason = Literal["order", "weather", "festival", "other"]
MIN_BASELINE_DAYS = 7
OWNER_EVENTS = frozenset(
    {"owner_view_opened", "prep_list_printed", "override_entered", "feedback_submitted"}
)


@dataclass(frozen=True)
class OwnerBusiness:
    code: str
    timezone: str
    status: str
    is_demo: bool
    open_time: dt.time
    close_time: dt.time
    sheet_id: str | None


@dataclass(frozen=True)
class ListLine:
    item_id: uuid.UUID
    item: str
    qty: int
    reason: str
    batch_size: int
    override_qty: int | None = None

    @property
    def make(self) -> int:
        return self.override_qty if self.override_qty is not None else self.qty


@dataclass(frozen=True)
class PrepList:
    target: dt.date
    state: Literal["use_numbers", "prep_as_usual", "baseline", "not_updated"]
    lines: list[ListLine]
    holiday: str | None = None


@dataclass(frozen=True)
class WeekMoney:
    week_start: dt.date
    days_logged: int
    waste: float
    lost_sales: float
    baseline_days: int
    usual_waste: float | None  # baseline average per logged day × days logged this week
    usual_lost: float | None

    @property
    def baseline_ready(self) -> bool:
        return self.usual_waste is not None


class OverrideIn(BaseModel):
    """US-11: a new quantity needs a reason (TC-11.2)."""

    item_id: uuid.UUID
    qty: int = Field(ge=0, le=100_000)
    reason: OverrideReason
    note: str | None = Field(default=None, max_length=200)

    @field_validator("note")
    @classmethod
    def _blank_note(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class FeedbackIn(BaseModel):
    """US-22: rating 1-5; a comment over 500 characters is trimmed, not refused (TC-22.2)."""

    rating: int = Field(ge=1, le=5)
    text: str | None = None

    @field_validator("text")
    @classmethod
    def _trim(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        return value[:500] or None


def _as_owner[T](conn: psycopg.Connection, token: str, work: Callable[[], T]) -> T:
    """Run ``work`` as the owner view, in pipeline mode (TC-8.2).

    The app server and the database are far apart (~230 ms a round trip), so statements
    are queued and sent together: BEGIN, the role and token settings go out with the first
    query whose result is read, and the resets go out with COMMIT.
    """
    with conn.pipeline(), conn.transaction():
        as_owner(conn, token)
        result = work()
        # Inside an outer transaction (tests, scripts) SET LOCAL would outlive this block.
        conn.execute("reset role")
        conn.execute("select set_config('prepwise.owner_token', '', true)")
        return result


def _resolve(conn: psycopg.Connection) -> OwnerBusiness | None:
    row = conn.execute(
        """select code, timezone, status::text, is_demo, open_time, close_time, sheet_id
           from businesses"""
    ).fetchone()
    return OwnerBusiness(*row) if row else None


def resolve(conn: psycopg.Connection, token: str) -> OwnerBusiness | None:
    """The business this link opens, or None for a wrong, rotated or missing token."""
    if not token:
        return None
    return _as_owner(conn, token, lambda: _resolve(conn))


def list_target(business: OwnerBusiness, now: dt.datetime | None = None) -> dt.date:
    """Same rule as the nightly run: after noon, tomorrow's list; before noon, today's."""
    return target_date_for(now or dt.datetime.now(dt.UTC), business.timezone)


def _prep_queries(conn: psycopg.Connection, target: dt.date) -> tuple[psycopg.Cursor, ...]:
    """Queue the list's three queries; in pipeline mode they share one round trip."""
    arm = conn.execute("select arm::text from experiment_assignments where date = %s", (target,))
    holiday = conn.execute(
        "select holiday_name from calendar where date = %s and (is_holiday or festival_flag)",
        (target,),
    )
    rows = conn.execute(
        """select i.id, i.name, r.recommended_qty, r.reason_text, i.batch_size,
                  (select o.actual_prep_qty from overrides o
                   where o.item_id = i.id and o.target_date = r.target_date
                   order by o.created_at desc limit 1)
           from recommendations r join items i on i.id = r.item_id
           where r.target_date = %s and i.active
           order by i.name""",
        (target,),
    )
    return arm, holiday, rows


def _prep_result(
    business: OwnerBusiness, target: dt.date, queued: tuple[psycopg.Cursor, ...]
) -> PrepList:
    arm_cur, holiday_cur, rows_cur = queued
    arm_row, holiday_row, rows = arm_cur.fetchone(), holiday_cur.fetchone(), rows_cur.fetchall()
    holiday = holiday_row[0] if holiday_row else None
    if business.status != "pilot" or arm_row is None:
        return PrepList(target, "baseline", [], holiday)
    if arm_row[0] == "control":
        return PrepList(target, "prep_as_usual", [], holiday)
    if not rows:
        return PrepList(target, "not_updated", [], holiday)
    return PrepList(target, "use_numbers", [ListLine(*r) for r in rows], holiday)


def _prep_list(conn: psycopg.Connection, business: OwnerBusiness, target: dt.date) -> PrepList:
    return _prep_result(business, target, _prep_queries(conn, target))


def prep_list(
    conn: psycopg.Connection, token: str, business: OwnerBusiness, target: dt.date
) -> PrepList:
    return _as_owner(conn, token, lambda: _prep_list(conn, business, target))


def _week_query(conn: psycopg.Connection, today: dt.date) -> psycopg.Cursor:
    week_start = today - dt.timedelta(days=today.weekday())
    return conn.execute(
        """select count(distinct log_date) filter (where log_date >= %(ws)s),
                  coalesce(sum(waste_money) filter (where log_date >= %(ws)s), 0)::float8,
                  coalesce(sum(lost_sales_money) filter (where log_date >= %(ws)s), 0)::float8,
                  count(distinct log_date) filter (where phase = 'baseline'
                                                     and log_date < %(ws)s),
                  coalesce(sum(waste_money) filter (where phase = 'baseline'
                                                      and log_date < %(ws)s), 0)::float8,
                  coalesce(sum(lost_sales_money) filter (where phase = 'baseline'
                                                           and log_date < %(ws)s), 0)::float8
           from item_day_all where log_date < %(today)s""",
        {"ws": week_start, "today": today},
    )


def _week_result(today: dt.date, cur: psycopg.Cursor) -> WeekMoney:
    week_start = today - dt.timedelta(days=today.weekday())
    row = cur.fetchone()
    if row is None:  # pragma: no cover - an aggregate always returns one row
        raise RuntimeError("aggregate returned no row")
    days, waste, lost, base_days, base_waste, base_lost = row
    if base_days < MIN_BASELINE_DAYS:
        return WeekMoney(week_start, days, waste, lost, base_days, None, None)
    return WeekMoney(
        week_start,
        days,
        waste,
        lost,
        base_days,
        base_waste / base_days * days,
        base_lost / base_days * days,
    )


def _week_money(conn: psycopg.Connection, today: dt.date) -> WeekMoney:
    return _week_result(today, _week_query(conn, today))


def week_money(conn: psycopg.Connection, token: str, today: dt.date) -> WeekMoney:
    """Week-to-date waste ₹ and lost-sales ₹ (Monday to yesterday) vs the baseline (US-13).

    "Usual" = the baseline phase's average ₹ per logged day × days logged this week.
    It needs at least 7 baseline days (TC-13.2). Uses item_day_all, the same ₹ rule as
    core_item_day; the demo business sees its own numbers but never enters a metric.
    """
    return _as_owner(conn, token, lambda: _week_money(conn, today))


@dataclass(frozen=True)
class OwnerPage:
    business: OwnerBusiness
    prep: PrepList
    week: WeekMoney
    demo_example_day: dt.date | None = None  # demo only: a past treatment day to show


def page(
    conn: psycopg.Connection,
    token: str,
    now: dt.datetime | None = None,
    demo_day: dt.date | None = None,
) -> OwnerPage | None:
    """Everything the owner page shows, in one transaction (few round trips: TC-8.2).

    ``demo_day`` lets the public demo show an earlier day's list; it is ignored for real
    businesses, whose owners only ever see the current list.
    """
    if not token:
        return None
    now = now or dt.datetime.now(dt.UTC)

    def work() -> OwnerPage | None:
        business = _resolve(conn)
        if business is None:
            return None
        target = list_target(business, now)
        example_cur = None
        if business.is_demo:
            if demo_day is not None and demo_day < target:
                target = demo_day
            example_cur = conn.execute(
                """select max(date) from experiment_assignments
                   where arm = 'treatment' and date < %s""",
                (list_target(business, now),),
            )
        today = local_today(business, now)
        # Everything below is queued and fetched in one round trip.
        prep_cur = _prep_queries(conn, target)
        week_cur = _week_query(conn, today)
        example_row = example_cur.fetchone() if example_cur else None
        prep = _prep_result(business, target, prep_cur)
        week = _week_result(today, week_cur)
        return OwnerPage(business, prep, week, example_row[0] if example_row else None)

    return _as_owner(conn, token, work)


def _event(conn: psycopg.Connection, name: str, props: dict[str, Any]) -> None:
    if name not in OWNER_EVENTS:
        raise ValueError(f"not an owner event: {name}")
    conn.execute(
        """insert into events (business_id, name, props)
           values (current_business_id(), %s, %s::jsonb)""",
        (name, json.dumps(props)),
    )


def record_event(
    conn: psycopg.Connection, token: str, name: str, props: dict[str, Any] | None = None
) -> None:
    """FR-18. Props carry dates, counts and flags only, never personal data (TC-19.2)."""
    _as_owner(conn, token, lambda: _event(conn, name, props or {}))


def save_override(
    conn: psycopg.Connection, token: str, target: dt.date, override: OverrideIn
) -> None:
    def work() -> None:
        conn.execute(
            """insert into overrides (item_id, target_date, actual_prep_qty, reason, note)
               values (%s, %s, %s, %s, %s)""",
            (override.item_id, target, override.qty, override.reason, override.note),
        )
        _event(
            conn, "override_entered", {"target_date": target.isoformat(), "reason": override.reason}
        )

    _as_owner(conn, token, work)


def save_feedback(conn: psycopg.Connection, token: str, feedback: FeedbackIn) -> None:
    def work() -> None:
        conn.execute(
            """insert into feedback (business_id, rating, text)
               values (current_business_id(), %s, %s)""",
            (feedback.rating, feedback.text),
        )
        _event(conn, "feedback_submitted", {"rating": feedback.rating})

    _as_owner(conn, token, work)


def local_today(business: OwnerBusiness, now: dt.datetime | None = None) -> dt.date:
    return (now or dt.datetime.now(dt.UTC)).astimezone(ZoneInfo(business.timezone)).date()
