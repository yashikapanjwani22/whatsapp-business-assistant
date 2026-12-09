"""Database reads and writes for the nightly run.

Writes are set-based (one statement per table via ``unnest``) because the runner and the
database can be far apart: a round trip per row would blow the 2-minute budget (NFR-1).
Every upsert only touches rows whose values changed, so re-running a date is a no-op
(TC-14.1) and "changed" counts are meaningful.
"""

from __future__ import annotations

import datetime as dt
import json
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from prepwise.pipeline.sheet_log import CleanLog, Issue

STALE_RUN = dt.timedelta(hours=2)
MAX_STORED_ISSUES = 200
CR_MIN, CR_MAX = 0.001, 0.999  # recommendations.critical_ratio is numeric(4,3) in (0, 1)


@dataclass(frozen=True)
class Business:
    id: uuid.UUID
    code: str
    timezone: str
    open_time: dt.time
    close_time: dt.time
    sheet_id: str | None
    status: str
    is_demo: bool
    is_synthetic: bool = False


@dataclass(frozen=True)
class Item:
    id: uuid.UUID
    name: str
    active: bool
    unit_price: float
    unit_cost: float
    salvage_value: float
    batch_size: int
    min_display_qty: int

    @property
    def critical_ratio(self) -> float:
        cr = (self.unit_price - self.unit_cost) / (self.unit_price - self.salvage_value)
        return min(max(round(cr, 3), CR_MIN), CR_MAX)


# ── runs ─────────────────────────────────────────────────────────────────────────────


def start_run(conn: psycopg.Connection) -> uuid.UUID | None:
    """Take the run lock (FR-20). None if another run holds it (TC-17.2).

    A run stuck as 'running' for over 2 hours (a killed job) is marked failed first.
    """
    with conn.transaction():
        conn.execute(
            """update pipeline_runs
               set status = 'failed', finished_at = now(),
                   warnings = warnings || '[{"rule": "stale_lock"}]'::jsonb
               where status = 'running' and started_at < now() - %s""",
            (STALE_RUN,),
        )
    try:
        with conn.transaction():
            row = conn.execute("insert into pipeline_runs default values returning id").fetchone()
    except psycopg.errors.UniqueViolation:
        return None
    return row[0] if row else None


def finish_run(
    conn: psycopg.Connection,
    run_id: uuid.UUID,
    status: str,
    target: dt.date | None,
    rows_ingested: int,
    rows_rejected: int,
    warnings: list[dict[str, Any]],
    stats: dict[str, int],
) -> None:
    with conn.transaction():
        conn.execute(
            """update pipeline_runs
               set status = %s, finished_at = clock_timestamp(), target_date = %s,
                   rows_ingested = %s, rows_rejected = %s, warnings = %s, stats = %s,
                   duration_ms = (extract(epoch from clock_timestamp() - started_at) * 1000)::int
               where id = %s""",
            (status, target, rows_ingested, rows_rejected, Jsonb(warnings), Jsonb(stats), run_id),
        )


def record_business(
    conn: psycopg.Connection,
    run_id: uuid.UUID,
    business: uuid.UUID,
    target: dt.date,
    status: str,
    step: str,
    arm: str | None,
    rows_ingested: int,
    rows_rejected: int,
    issues: Sequence[Issue],
) -> None:
    stored = [i.as_json() for i in issues[:MAX_STORED_ISSUES]]
    with conn.transaction():
        conn.execute(
            """insert into run_businesses (run_id, business_id, target_date, status, step, arm,
                                           rows_ingested, rows_rejected, warnings)
               values (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                run_id,
                business,
                target,
                status,
                step,
                arm,
                rows_ingested,
                rows_rejected,
                Jsonb(stored),
            ),
        )


def already_done(conn: psycopg.Connection, business: uuid.UUID, target: dt.date) -> bool:
    """Did a run already succeed for this business and date? (the 05:00 catch-up skips it)"""
    row = conn.execute(
        """select 1 from run_businesses
           where business_id = %s and target_date = %s and status = 'success' limit 1""",
        (business, target),
    ).fetchone()
    return row is not None


# ── reads ────────────────────────────────────────────────────────────────────────────


def load_businesses(
    conn: psycopg.Connection, codes: Sequence[str] | None, synthetic: bool = False
) -> list[Business]:
    """Businesses the pipeline serves: status baseline or pilot (optionally only ``codes``).

    The nightly run serves real (and demo) businesses; the synthetic replay serves only
    SYNTHETIC ones, so the two never mix (0007).
    """
    query = """select id, code, timezone, open_time, close_time, sheet_id, status::text, is_demo,
                      is_synthetic
               from businesses
               where status in ('baseline', 'pilot') and is_synthetic = %s"""
    params: tuple[Any, ...] = (synthetic,)
    if codes:
        query += " and code = any(%s)"
        params = (synthetic, list(codes))
    rows = conn.execute(query + " order by code", params).fetchall()
    return [Business(*r) for r in rows]


def load_items(conn: psycopg.Connection, business: uuid.UUID) -> list[Item]:
    rows = conn.execute(
        """select id, name, active, unit_price::float8, unit_cost::float8, salvage_value::float8,
                  batch_size, min_display_qty
           from items where business_id = %s order by name""",
        (business,),
    ).fetchall()
    return [Item(*r) for r in rows]


def load_history(conn: psycopg.Connection, business: uuid.UUID, cutoff: dt.date) -> pd.DataFrame:
    rows = conn.execute(
        """select item_id, log_date, made_qty, leftover_qty, sold_qty, sold_out_at
           from daily_logs where business_id = %s and log_date <= %s
           order by item_id, log_date""",
        (business, cutoff),
    ).fetchall()
    columns = ["item_id", "log_date", "made", "left", "sold", "sold_out_at"]
    return pd.DataFrame(rows, columns=columns)


def closed_days(conn: psycopg.Connection, business: uuid.UUID) -> set[dt.date]:
    rows = conn.execute(
        "select day from business_days where business_id = %s and not is_open", (business,)
    ).fetchall()
    return {r[0] for r in rows}


def calendar_note(conn: psycopg.Connection, day: dt.date) -> str | None:
    """Holiday or festival name for the day, if any."""
    row = conn.execute(
        "select holiday_name from calendar where date = %s and (is_holiday or festival_flag)",
        (day,),
    ).fetchone()
    return row[0] if row and row[0] else None


def arm_for(conn: psycopg.Connection, business: Business, day: dt.date) -> str | None:
    """The pre-registered arm. None for a pilot day with no plan (shown as control)."""
    if business.status != "pilot":
        return "control"  # baseline: the owner preps as usual while history builds up
    row = conn.execute(
        "select arm::text from experiment_assignments where business_id = %s and date = %s",
        (business.id, day),
    ).fetchone()
    return row[0] if row else None


def latest_overrides(
    conn: psycopg.Connection, business: uuid.UUID, day: dt.date
) -> dict[uuid.UUID, int]:
    """The owner's latest override per item for the day (US-11)."""
    rows = conn.execute(
        """select distinct on (o.item_id) o.item_id, o.actual_prep_qty
           from overrides o join items i on i.id = o.item_id
           where i.business_id = %s and o.target_date = %s
           order by o.item_id, o.created_at desc""",
        (business, day),
    ).fetchall()
    return {r[0]: r[1] for r in rows}


# ── writes ───────────────────────────────────────────────────────────────────────────


def upsert_logs(
    conn: psycopg.Connection,
    business: uuid.UUID,
    logs: Sequence[CleanLog],
    synthetic: bool = False,
) -> list[tuple[uuid.UUID, dt.date, bool]]:
    """Insert or update Sheet logs. Returns (item, date, inserted?) for rows that changed.

    A SYNTHETIC business's rows get source 'synthetic' and is_synthetic = true."""
    if not logs:
        return []
    rows = conn.execute(
        """insert into daily_logs (business_id, item_id, log_date, made_qty, leftover_qty,
                                   sold_out_at, source, is_synthetic)
           select %s, t.item_id, t.log_date, t.made, t.left_qty, t.sold_out,
                  %s::log_source, %s
           from unnest(%s::uuid[], %s::date[], %s::int[], %s::int[], %s::time[])
                as t(item_id, log_date, made, left_qty, sold_out)
           on conflict (item_id, log_date) do update
               set made_qty = excluded.made_qty, leftover_qty = excluded.leftover_qty,
                   sold_out_at = excluded.sold_out_at, ingested_at = now()
               where (daily_logs.made_qty, daily_logs.leftover_qty, daily_logs.sold_out_at)
                     is distinct from (excluded.made_qty, excluded.leftover_qty,
                                       excluded.sold_out_at)
           returning item_id, log_date, (xmax = 0)""",
        (
            business,
            "synthetic" if synthetic else "sheet",
            synthetic,
            [x.item_id for x in logs],
            [x.log_date for x in logs],
            [x.made for x in logs],
            [x.left for x in logs],
            [x.sold_out_at for x in logs],
        ),
    ).fetchall()
    return [(r[0], r[1], bool(r[2])) for r in rows]


def upsert_business_days(
    conn: psycopg.Connection,
    business: uuid.UUID,
    open_days: Iterable[dt.date],
    closed: Iterable[dt.date],
) -> None:
    days = [(d, True) for d in sorted(open_days)] + [(d, False) for d in sorted(closed)]
    if not days:
        return
    conn.execute(
        """insert into business_days (business_id, day, is_open)
           select %s, t.day, t.is_open from unnest(%s::date[], %s::bool[]) as t(day, is_open)
           on conflict (business_id, day) do update set is_open = excluded.is_open
               where business_days.is_open is distinct from excluded.is_open""",
        (business, [d for d, _ in days], [o for _, o in days]),
    )


def upsert_demand(
    conn: psycopg.Connection, rows: pd.DataFrame, method: Sequence[str], run_id: uuid.UUID
) -> None:
    """``rows`` has item_id, log_date, demand."""
    if rows.empty:
        return
    conn.execute(
        """insert into demand_estimates (item_id, log_date, demand_est, method, run_id)
           select t.item_id, t.log_date, round(t.demand::numeric, 2), t.method, %s
           from unnest(%s::uuid[], %s::date[], %s::float8[], %s::text[])
                as t(item_id, log_date, demand, method)
           on conflict (item_id, log_date) do update
               set demand_est = excluded.demand_est, method = excluded.method,
                   run_id = excluded.run_id
               where (demand_estimates.demand_est, demand_estimates.method)
                     is distinct from (excluded.demand_est, excluded.method)""",
        (
            run_id,
            rows["item_id"].tolist(),
            rows["log_date"].tolist(),
            rows["demand"].astype(float).tolist(),
            list(method),
        ),
    )


def upsert_forecasts(
    conn: psycopg.Connection,
    target: dt.date,
    rows: Sequence[tuple[uuid.UUID, str, float, float | None, float | None, float | None]],
    run_id: uuid.UUID,
) -> None:
    """(item, model, point, p10, p50, p90) for the target date."""
    if not rows:
        return
    conn.execute(
        """insert into forecasts (item_id, target_date, model, point, p10, p50, p90, run_id)
           select t.item_id, %s, t.model, round(t.point::numeric, 2), round(t.p10::numeric, 2),
                  round(t.p50::numeric, 2), round(t.p90::numeric, 2), %s
           from unnest(%s::uuid[], %s::text[], %s::float8[], %s::float8[], %s::float8[],
                       %s::float8[]) as t(item_id, model, point, p10, p50, p90)
           on conflict (item_id, target_date, model) do update
               set point = excluded.point, p10 = excluded.p10, p50 = excluded.p50,
                   p90 = excluded.p90, run_id = excluded.run_id, created_at = now()""",
        (target, run_id, *[list(col) for col in zip(*rows, strict=True)]),
    )


def upsert_recommendations(
    conn: psycopg.Connection,
    target: dt.date,
    arm: str,
    rows: Sequence[tuple[uuid.UUID, int, float, str]],
    run_id: uuid.UUID,
) -> None:
    """(item, qty, critical ratio, reason) for the target date. The latest run wins (D2)."""
    if not rows:
        return
    conn.execute(
        """insert into recommendations (item_id, target_date, arm, recommended_qty,
                                        critical_ratio, reason_text, run_id)
           select t.item_id, %s, %s::experiment_arm, t.qty, t.cr, t.reason, %s
           from unnest(%s::uuid[], %s::int[], %s::numeric[], %s::text[])
                as t(item_id, qty, cr, reason)
           on conflict (item_id, target_date) do update
               set arm = excluded.arm, recommended_qty = excluded.recommended_qty,
                   critical_ratio = excluded.critical_ratio, reason_text = excluded.reason_text,
                   run_id = excluded.run_id
               where (recommendations.arm, recommendations.recommended_qty,
                      recommendations.critical_ratio, recommendations.reason_text)
                     is distinct from (excluded.arm, excluded.recommended_qty,
                                       excluded.critical_ratio, excluded.reason_text)""",
        (target, arm, run_id, *[list(col) for col in zip(*rows, strict=True)]),
    )


def log_submitted_events(
    conn: psycopg.Connection, business: uuid.UUID, dates: dict[dt.date, int]
) -> None:
    """FR-18: one event per newly logged date. Props hold a date and a count only."""
    if not dates:
        return
    props = [json.dumps({"log_date": d.isoformat(), "rows": n}) for d, n in sorted(dates.items())]
    conn.execute(
        """insert into events (business_id, name, props)
           select %s, 'log_submitted', p::jsonb from unnest(%s::text[]) as t(p)""",
        (business, props),
    )
