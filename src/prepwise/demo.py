"""Public demo business (FR-17, US-23) from the CC0 "Bakery" dataset (S39, Edinburgh).

DEMO DATA (public dataset). Nothing here is from an Indian business or a real pilot.

* Demand: units of 7 daily-baked items sold per trading day, with the time of every sale,
  from the dataset (aggregated into ``data/demo/bread_basket_daily.csv``; CC0 allows this).
* Calendar: the dataset's 161 days (23 whole weeks) are replayed in a loop so the demo
  always has a "yesterday". Weekdays line up with the original days.
* The owner is simulated: on baseline and control days they make "same weekday last week
  + 15%" (the gut-feel proxy from the backtest, research E01); on treatment days they make
  exactly Prepwise's number. Made − demand gives leftovers; when demand exceeds Made, the
  item sells out at the time of the Made-th sale that day.
* Money: ₹ prices and costs are illustrative assumptions (cost ≈ 35% of price, as in the
  backtest). Demo rows have source 'demo' and never enter a metric (core_item_day).
"""

from __future__ import annotations

import csv
import datetime as dt
import math
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import psycopg

from prepwise.db import hash_token
from prepwise.pipeline.experiment import plan_calendar

DEMO_CODE = "DEMO-bakery"
# Public on purpose: the demo is public data and the app never lets the demo write.
DEMO_TOKEN = "public-demo-bread-basket-cc0"  # noqa: S105 - not a secret
DAILY_CSV = Path(__file__).resolve().parents[2] / "data" / "demo" / "bread_basket_daily.csv"
DATASET_START = dt.date(2016, 10, 30)  # a Sunday
CYCLE_DAYS = 161  # 23 whole weeks, so weekdays stay aligned
OPEN, CLOSE = dt.time(8, 0), dt.time(17, 0)
GUT_FEEL_BUFFER = 0.15
BASELINE_DAYS = 28
EXPERIMENT_SEED = 20161030
PLAN_WEEKS = 4


@dataclass(frozen=True)
class DemoItem:
    source_name: str  # name in the dataset
    name: str  # name shown in the demo
    unit_price: float
    unit_cost: float
    salvage_value: float
    batch_size: int
    min_display_qty: int


# ASSUMPTION: illustrative ₹ economics; the dataset has no prices or costs.
DEMO_ITEMS = (
    DemoItem("Bread", "Bread loaf", 60, 21, 0, 6, 6),
    DemoItem("Farm House", "Farmhouse loaf", 80, 28, 0, 2, 2),
    DemoItem("Pastry", "Pastry", 50, 18, 0, 6, 0),
    DemoItem("Medialuna", "Medialuna (croissant)", 40, 14, 0, 6, 0),
    DemoItem("Cake", "Cake slice", 70, 25, 10, 8, 0),
    DemoItem("Cookies", "Cookies", 25, 8, 0, 6, 0),
    DemoItem("Sandwich", "Sandwich", 90, 32, 0, 1, 2),
)


# ── one-off: raw dataset → committed daily file ──────────────────────────────────────


def build_daily(raw_csv: Path) -> pd.DataFrame:
    """Aggregate ``bakery_sales_revised.csv`` (M/D/Y) into item × trading-day rows.

    Every trading day gets a row per demo item (0 when it didn't sell). ``sale_minutes``
    lists the minute of day of each unit sold, for sell-out times.
    """
    raw = pd.read_csv(raw_csv)
    ts = pd.to_datetime(raw["date_time"], format="%m/%d/%Y %H:%M")
    raw = raw.assign(
        day=(ts.dt.normalize() - pd.Timestamp(DATASET_START)).dt.days,
        minute=ts.dt.hour * 60 + ts.dt.minute,
    )
    raw = raw[raw["day"] < CYCLE_DAYS]
    trading_days = sorted(raw["day"].unique())
    rows = []
    for day in trading_days:
        on_day = raw[raw["day"] == day]
        for item in DEMO_ITEMS:
            minutes = sorted(on_day.loc[on_day["Item"] == item.source_name, "minute"])
            rows.append(
                {
                    "day": int(day),
                    "item": item.source_name,
                    "demand": len(minutes),
                    "sale_minutes": " ".join(str(m) for m in minutes),
                }
            )
    return pd.DataFrame(rows)


def write_daily(daily: pd.DataFrame, path: Path = DAILY_CSV) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    daily.to_csv(path, index=False, lineterminator="\n")


@dataclass(frozen=True)
class DayDemand:
    demand: int
    sale_minutes: tuple[int, ...]


def load_daily(path: Path = DAILY_CSV) -> dict[int, dict[str, DayDemand]]:
    """day index → item (dataset name) → demand. Missing days were closed."""
    out: dict[int, dict[str, DayDemand]] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            minutes = tuple(int(m) for m in row["sale_minutes"].split())
            out.setdefault(int(row["day"]), {})[row["item"]] = DayDemand(
                int(row["demand"]), minutes
            )
    return out


def dataset_day(day: dt.date) -> int:
    """Which dataset day a calendar day replays (same weekday, looping every 23 weeks)."""
    return (day - DATASET_START).days % CYCLE_DAYS


# ── the simulated owner ──────────────────────────────────────────────────────────────


def gut_feel(last_week_sold: int | None, fallback: float) -> int:
    base = last_week_sold if last_week_sold is not None else fallback
    return max(math.ceil(base * (1 + GUT_FEEL_BUFFER)), 1)


def simulate(made: int, demand: DayDemand) -> tuple[int, dt.time | None]:
    """Leftover and sell-out time for a day where ``made`` units were prepared."""
    if demand.demand <= made:
        return made - demand.demand, None
    if made == 0:
        return 0, None
    minute = demand.sale_minutes[made - 1]  # the last unit went with the Made-th sale
    sold_out = dt.time(minute // 60, minute % 60)
    if not OPEN <= sold_out <= CLOSE:
        sold_out = None  # outside opening hours: the database (and Sheet) would refuse it
    return 0, sold_out


# ── database ─────────────────────────────────────────────────────────────────────────


def ensure_business(conn: psycopg.Connection) -> uuid.UUID:
    """Create the demo business and its items if they don't exist. Returns its id."""
    with conn.transaction():
        row = conn.execute("select id from businesses where code = %s", (DEMO_CODE,)).fetchone()
        if row is None:
            row = conn.execute(
                """insert into businesses (code, type, city, timezone, open_time, close_time,
                                           owner_link_token_hash, status, is_demo)
                   values (%s, 'bakery', 'Edinburgh (public dataset)', 'Asia/Kolkata',
                           %s, %s, %s, 'pilot', true)
                   returning id""",
                (DEMO_CODE, OPEN, CLOSE, hash_token(DEMO_TOKEN)),
            ).fetchone()
        if row is None:  # pragma: no cover - insert ... returning always yields a row
            raise RuntimeError("could not create the demo business")
        business: uuid.UUID = row[0]
        with conn.cursor() as cur:
            cur.executemany(
                """insert into items (business_id, name, unit_price, unit_cost, salvage_value,
                                      batch_size, min_display_qty)
                   values (%s, %s, %s, %s, %s, %s, %s)
                   on conflict (business_id, name) do nothing""",
                [
                    (
                        business,
                        i.name,
                        i.unit_price,
                        i.unit_cost,
                        i.salvage_value,
                        i.batch_size,
                        i.min_display_qty,
                    )
                    for i in DEMO_ITEMS
                ],
            )
    return business


def _items(conn: psycopg.Connection, business: uuid.UUID) -> dict[str, uuid.UUID]:
    """Dataset name → item id."""
    names = {i.name: i.source_name for i in DEMO_ITEMS}
    rows = conn.execute("select id, name from items where business_id = %s", (business,))
    return {names[name]: item_id for item_id, name in rows.fetchall() if name in names}


def last_logged(conn: psycopg.Connection, business: uuid.UUID) -> dt.date | None:
    row = conn.execute(
        "select max(log_date) from daily_logs where business_id = %s", (business,)
    ).fetchone()
    return row[0] if row else None


def ensure_plan(
    conn: psycopg.Connection, business: uuid.UUID, start: dt.date, until: dt.date
) -> None:
    """Pre-registered calendar from ``start`` through ``until``, added in 2-week blocks.

    Each block is planned once (seeded by its offset from ``start``) and never changed,
    so extending the demo's calendar can't rewrite days already published.
    """
    row = conn.execute(
        "select max(date) from experiment_assignments where business_id = %s", (business,)
    ).fetchone()
    block_start = row[0] + dt.timedelta(days=1) if row and row[0] else start
    with conn.transaction(), conn.cursor() as cur:
        while block_start <= until:
            offset = (block_start - start).days
            plan = plan_calendar(block_start, 2, EXPERIMENT_SEED + offset)
            cur.executemany(
                """insert into experiment_assignments (business_id, date, arm, block_id)
                   values (%s, %s, %s, %s) on conflict (business_id, date) do nothing""",
                [(business, a.date, a.arm, offset // 7 + a.block_id) for a in plan],
            )
            block_start += dt.timedelta(days=14)


def log_day(
    conn: psycopg.Connection,
    business: uuid.UUID,
    day: dt.date,
    daily: dict[int, dict[str, DayDemand]],
) -> int:
    """Write the simulated owner's log for ``day``. Returns rows written (0 if closed)."""
    demand = daily.get(dataset_day(day))
    items = _items(conn, business)
    with conn.transaction():
        if demand is None:
            conn.execute(
                """insert into business_days (business_id, day, is_open) values (%s, %s, false)
                   on conflict (business_id, day) do update set is_open = false""",
                (business, day),
            )
            return 0
        arm = conn.execute(
            "select arm::text from experiment_assignments where business_id = %s and date = %s",
            (business, day),
        ).fetchone()
        recs = dict(
            conn.execute(
                """select r.item_id, r.recommended_qty from recommendations r
                   join items i on i.id = r.item_id
                   where i.business_id = %s and r.target_date = %s""",
                (business, day),
            ).fetchall()
        )
        last_week = dict(
            conn.execute(
                "select item_id, sold_qty from daily_logs where business_id = %s and log_date = %s",
                (business, day - dt.timedelta(days=7)),
            ).fetchall()
        )
        rows = []
        for source_name, item_id in items.items():
            d = demand[source_name]
            if arm and arm[0] == "treatment" and item_id in recs:
                made = recs[item_id]
            else:
                made = gut_feel(last_week.get(item_id), d.demand)
            left, sold_out = simulate(made, d)
            rows.append((business, item_id, day, made, left, sold_out))
        with conn.cursor() as cur:
            cur.executemany(
                """insert into daily_logs (business_id, item_id, log_date, made_qty, leftover_qty,
                                           sold_out_at, source, is_synthetic)
                   values (%s, %s, %s, %s, %s, %s, 'demo', false)
                   on conflict (item_id, log_date) do nothing""",
                rows,
            )
        conn.execute(
            """insert into business_days (business_id, day, is_open) values (%s, %s, true)
               on conflict (business_id, day) do nothing""",
            (business, day),
        )
    return len(rows)


def days_to_log(last: dt.date | None, yesterday: dt.date, history_days: int) -> Iterable[dt.date]:
    start = last + dt.timedelta(days=1) if last else yesterday - dt.timedelta(history_days - 1)
    day = start
    while day <= yesterday:
        yield day
        day += dt.timedelta(days=1)


def experiment_start(first_day: dt.date) -> dt.date:
    """The Monday on or after the end of the 28-day baseline."""
    day = first_day + dt.timedelta(days=BASELINE_DAYS)
    return day + dt.timedelta(days=(7 - day.weekday()) % 7)


def tick(conn: psycopg.Connection, today: dt.date, history_days: int = 56) -> int:
    """Log the demo up to the day before ``today`` (the next list's date): plan, run the
    pipeline where a day still needs its list, then let the simulated owner log it.

    The first call backfills ``history_days`` days (28 baseline, then the experiment).
    Later calls (nightly, before ``prepwise run``) add the days since the last one.
    Returns the number of days logged.
    """
    from prepwise.pipeline.run import RunOptions, run_pipeline

    business = ensure_business(conn)
    daily = load_daily()
    yesterday = today - dt.timedelta(days=1)
    last = last_logged(conn, business)
    first_row = conn.execute(
        "select min(log_date) from daily_logs where business_id = %s", (business,)
    ).fetchone()
    first = (
        first_row[0]
        if first_row and first_row[0]
        else yesterday - dt.timedelta(days=history_days - 1)
    )
    start = experiment_start(first)
    ensure_plan(conn, business, start, today + dt.timedelta(days=14))
    logged = 0
    for day in days_to_log(last, yesterday, history_days):
        if day >= start:
            has_list = conn.execute(
                """select 1 from recommendations r join items i on i.id = r.item_id
                   where i.business_id = %s and r.target_date = %s limit 1""",
                (business, day),
            ).fetchone()
            if has_list is None:
                options = RunOptions(codes=[DEMO_CODE], target=day, force=True, send_email=False)
                run_pipeline(conn, None, None, None, options)
        logged += 1 if log_day(conn, business, day, daily) else 0
    return logged
