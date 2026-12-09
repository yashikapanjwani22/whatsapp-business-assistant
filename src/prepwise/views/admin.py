"""Admin view data (FR-14, FR-16; US-15 to US-18, US-24).

Runs as the table owner, after sign-in (``prepwise.views.auth``). In demo mode the app
passes ``demo_only=True`` and sees only the demo business. Metric SQL follows
docs/metrics.md; "real" metrics use core_item_day, which never contains demo rows.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg.rows import dict_row

STATUSES = ("prospect", "onboarding", "baseline", "pilot", "ended")


@dataclass(frozen=True)
class BusinessRow:
    id: uuid.UUID
    code: str
    status: str
    is_demo: bool
    city: str
    type: str
    is_synthetic: bool = False


def businesses(conn: psycopg.Connection, demo_only: bool = False) -> list[BusinessRow]:
    query = "select id, code, status::text, is_demo, city, type, is_synthetic from businesses"
    if demo_only:
        query += " where is_demo"
    rows = conn.execute(query + " order by is_demo, code").fetchall()
    return [BusinessRow(*r) for r in rows]


def _view(business: BusinessRow) -> str:
    """The demo business reads its own rows from item_day_all; real ones use core_item_day."""
    return "item_day_all" if business.is_demo else "core_item_day"


def compliance(conn: psycopg.Connection, business: BusinessRow, today: dt.date) -> dict[str, Any]:
    """Logging compliance (metrics.md): open days where every active item was logged."""
    row = conn.execute(
        """with open_days as (
               select day from business_days
               where business_id = %(b)s and is_open and day < %(today)s
           ),
           active as (select count(*) as n from items where business_id = %(b)s and active),
           logged as (
               select d.log_date, count(*) as n from daily_logs d
               join items i on i.id = d.item_id and i.active
               where d.business_id = %(b)s group by d.log_date
           )
           select count(*) as open_days,
                  count(*) filter (where l.n >= a.n) as complete_days
           from open_days o cross join active a
           left join logged l on l.log_date = o.day""",
        {"b": business.id, "today": today},
    ).fetchone()
    open_days, complete = row if row else (0, 0)
    pct = round(100.0 * complete / open_days, 1) if open_days else None
    return {"open_days": open_days, "complete_days": complete, "compliance_pct": pct}


def follow_rate(conn: psycopg.Connection, business: BusinessRow) -> dict[str, Any]:
    """Share of treatment item-days made within ±10% of the recommendation (H4)."""
    row = conn.execute(
        f"""select count(*),
                   count(*) filter (where abs(made_qty - recommended_qty)
                                          <= 0.10 * recommended_qty)
            from {_view(business)}
            where business_id = %s and arm = 'treatment' and recommended_qty > 0""",  # noqa: S608
        (business.id,),
    ).fetchone()
    days, followed = row if row else (0, 0)
    return {
        "treatment_item_days": days,
        "follow_rate_pct": round(100.0 * followed / days, 1) if days else None,
    }


def last_run(conn: psycopg.Connection, business: BusinessRow) -> dict[str, Any] | None:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            """select rb.target_date, rb.status::text as status, rb.step, rb.arm::text as arm,
                      rb.rows_ingested, rb.rows_rejected, rb.warnings, rb.finished_at,
                      p.duration_ms
               from run_businesses rb join pipeline_runs p on p.id = rb.run_id
               where rb.business_id = %s
               order by rb.finished_at desc limit 1""",
            (business.id,),
        ).fetchone()


def item_table(conn: psycopg.Connection, business: BusinessRow) -> list[dict[str, Any]]:
    """Per item: critical ratio, WAPE (p50 vs estimated demand), ₹ lost per logged day,
    overrides. WAPE is diagnostic only; ₹ decides (metrics.md)."""
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            f"""select i.id, i.name, i.active, i.unit_price::float8 as price,
                       i.unit_cost::float8 as cost, i.salvage_value::float8 as salvage,
                       i.batch_size, i.min_display_qty,
                       round((i.unit_price - i.unit_cost)
                             / (i.unit_price - i.salvage_value), 2)::float8 as critical_ratio,
                       (select round(100 * sum(abs(f.p50 - c.demand_est))
                                     / nullif(sum(c.demand_est), 0), 1)::float8
                        from forecasts f join {_view(business)} c
                          on c.item_id = f.item_id and c.log_date = f.target_date
                        where f.item_id = i.id) as wape_pct,
                       (select round(avg(c.waste_money + c.lost_sales_money), 2)::float8
                        from {_view(business)} c where c.item_id = i.id) as money_lost_per_day,
                       (select count(*) from overrides o where o.item_id = i.id) as overrides
                from items i where i.business_id = %s
                order by i.active desc, i.name""",  # noqa: S608 - view name from a fixed pair
            (business.id,),
        ).fetchall()


def calendar(conn: psycopg.Connection, business: BusinessRow) -> list[tuple[dt.date, str, int]]:
    rows = conn.execute(
        """select date, arm::text, block_id from experiment_assignments
           where business_id = %s order by date""",
        (business.id,),
    ).fetchall()
    return [(r[0], r[1], r[2]) for r in rows]


def money_by_group(conn: psycopg.Connection, business: BusinessRow) -> list[dict[str, Any]]:
    """North Star per group (baseline / control / treatment), metrics.md."""
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            f"""select coalesce(arm::text, phase) as grp, count(*) as item_days,
                       round(avg(waste_money + lost_sales_money), 2)::float8
                           as money_lost_per_item_day,
                       round(100.0 * avg(sold_out::int), 1)::float8 as sell_out_pct
                from {_view(business)} where business_id = %s
                group by 1 order by 1""",  # noqa: S608
            (business.id,),
        ).fetchall()


def recent_feedback(conn: psycopg.Connection, business: BusinessRow) -> list[tuple[Any, ...]]:
    return conn.execute(
        """select created_at, rating, text from feedback where business_id = %s
           order by created_at desc limit 10""",
        (business.id,),
    ).fetchall()


def checkins(conn: psycopg.Connection, business: BusinessRow) -> list[tuple[dt.date, str]]:
    rows = conn.execute(
        """select date, notes from checkins where business_id = %s
           order by date desc, created_at desc""",
        (business.id,),
    ).fetchall()
    return [(r[0], r[1]) for r in rows]


# ── edits ────────────────────────────────────────────────────────────────────────────


def set_status(conn: psycopg.Connection, business: BusinessRow, status: str) -> None:
    if status not in STATUSES:
        raise ValueError(f"unknown status {status!r}")
    with conn.transaction():
        conn.execute(
            "update businesses set status = %s::business_status where id = %s",
            (status, business.id),
        )


def update_item(
    conn: psycopg.Connection,
    item_id: uuid.UUID,
    *,
    unit_price: float,
    unit_cost: float,
    salvage_value: float,
    batch_size: int,
    min_display_qty: int,
    active: bool,
) -> None:
    """Quick item edit. Money rules are checked by ItemEconomics first, then the database."""
    from prepwise.costs import ItemEconomics

    ItemEconomics(
        unit_price=unit_price,
        unit_cost=unit_cost,
        salvage_value=salvage_value,
        batch_size=batch_size,
        min_display_qty=min_display_qty,
    )
    with conn.transaction():
        conn.execute(
            """update items set unit_price = %s, unit_cost = %s, salvage_value = %s,
                                batch_size = %s, min_display_qty = %s, active = %s
               where id = %s""",
            (unit_price, unit_cost, salvage_value, batch_size, min_display_qty, active, item_id),
        )


def add_checkin(conn: psycopg.Connection, business: BusinessRow, day: dt.date, notes: str) -> None:
    notes = notes.strip()
    if not notes:
        raise ValueError("notes are empty")
    with conn.transaction():
        conn.execute(
            "insert into checkins (business_id, date, notes) values (%s, %s, %s)",
            (business.id, day, notes),
        )
