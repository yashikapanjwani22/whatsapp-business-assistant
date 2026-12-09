"""SYNTHETIC switchback (D1, Stage 8–9): simulated owners, real pipeline.

SYNTHETIC. There are no real pilot businesses. Three businesses are built from public
bakery transaction data, and a simulated owner runs each one day by day through the
real nightly pipeline: the owner fills an in-memory copy of the Daily-log Sheet, the
pipeline reads it, plans the next day and writes the list back, and the owner reads it.
The design, parameters and seeds are pre-registered in docs/experiment-design.md.

Per simulated day D:
  1. 22:30 the evening before: ``run_pipeline`` plans D (target D, ``synthetic=True``).
  2. Day D: the owner decides how much to make (rules below) and, at closing, logs
     Made, Left and the sell-out time. Demand is the dataset's units sold that day.

The simulated owner (parameters in ``OwnerModel``):
  * gut feel = units sold on the same weekday last week (as logged; it can't see unmet
    demand) × (1 + buffer) × lognormal noise, rounded up;
  * on treatment days, follows Prepwise's list with probability ``follow_prob`` (a whole
    day at a time), otherwise uses gut feel; on baseline and control days, gut feel;
  * mistypes Left as more than Made on ``typo_rate`` of rows; the pipeline rejects the
    row and the owner corrects it the next day;
  * an item sells out at the time of the Made-th sale; a day with no sales was closed.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import psycopg

from prepwise.demo import DayDemand
from prepwise.onboarding import BusinessIn, ItemIn, create_business, upsert_items
from prepwise.pipeline.experiment import plan_calendar, save_calendar
from prepwise.sheets import COL, FIRST_DATA_ROW, LOG_TAB

ROOT = Path(__file__).resolve().parents[2]
STATE_DIR = ROOT / "data" / "pilots" / "synthetic"  # git-ignored: simulated Sheets

# Pre-registered calendar (docs/experiment-design.md). Simulated dates, not real ones.
SIM_START = dt.date(2026, 10, 26)  # Monday: baseline starts
BASELINE_DAYS = 14
SWITCHBACK_WEEKS = 4
SWITCHBACK_START = SIM_START + dt.timedelta(days=BASELINE_DAYS)  # Mon 9 Nov 2026
SIM_END = SWITCHBACK_START + dt.timedelta(days=7 * SWITCHBACK_WEEKS - 1)  # Sun 6 Dec 2026
EVENING_UTC = dt.time(17, 0)  # 22:30 in India: the nightly run

EUR_TO_INR = 90.0  # ASSUMPTION, as in the backtest
COST_SHARE = 0.35  # ASSUMPTION, as in the backtest
FRENCH_ITEMS = 12
FRENCH_SERVICES = frozenset({"COUPE"})  # bread slicing, not a product


@dataclass(frozen=True)
class OwnerModel:
    """The simulated owner's behaviour. Primary values are pre-registered."""

    buffer: float = 0.15  # E01: owners add 10–20% "to be safe"
    noise_sigma: float = 0.10  # day-to-day judgement, lognormal
    follow_prob: float = 0.85  # share of treatment days the owner uses the list
    typo_rate: float = 0.01  # rows logged with Left > Made, fixed the next day


@dataclass(frozen=True)
class SimItem:
    source_name: str
    name: str
    unit_price: float
    unit_cost: float
    salvage_value: float = 0.0
    batch_size: int = 1
    min_display_qty: int = 0


@dataclass(frozen=True)
class Spec:
    code: str
    city: str
    dataset: str  # "french_bakery" | "bread_basket"
    window_start: dt.date  # dataset Monday replayed as SIM_START
    open_time: dt.time
    close_time: dt.time
    seed: int  # experiment calendar seed (pre-registered)
    note: str = ""

    def dataset_day(self, sim_day: dt.date) -> dt.date:
        return self.window_start + (sim_day - SIM_START)


SPECS = (
    Spec(
        "SYN-FR-A",
        "France (public dataset, autumn 2021)",
        "french_bakery",
        dt.date(2021, 10, 4),
        dt.time(7, 0),
        dt.time(20, 30),
        seed=8101,
        note="French bakery (S27), 4 Oct – 14 Nov 2021",
    ),
    Spec(
        "SYN-FR-B",
        "France (public dataset, winter 2022)",
        "french_bakery",
        dt.date(2022, 1, 10),
        dt.time(7, 0),
        dt.time(20, 30),
        seed=8102,
        note="Same French bakery (S27), 10 Jan – 20 Feb 2022; closed Wednesdays",
    ),
    Spec(
        "SYN-UK",
        "Edinburgh (public dataset, winter 2017)",
        "bread_basket",
        dt.date(2017, 1, 9),
        dt.time(8, 0),
        dt.time(17, 0),
        seed=8103,
        note="Bread Basket, Edinburgh (S39, CC0), 9 Jan – 19 Feb 2017",
    ),
)

Demand = dict[dt.date, dict[str, DayDemand]]  # dataset day → item → demand


# ── data ─────────────────────────────────────────────────────────────────────────────


def _per_day(frame: pd.DataFrame) -> Demand:
    """frame: date, item, minute, qty (one row per sale line) → demand per day and item."""
    out: Demand = {}
    for (day, item), group in frame.groupby(["date", "item"], sort=True):
        minutes: list[int] = []
        for minute, qty in zip(group["minute"], group["qty"], strict=True):
            minutes += [int(minute)] * int(qty)
        out.setdefault(day, {})[str(item)] = DayDemand(len(minutes), tuple(sorted(minutes)))
    return out


def load_french_bakery(csv_path: Path) -> tuple[Demand, pd.DataFrame]:
    """S27 lines → (demand, median € price per article). Returns are dropped."""
    raw = pd.read_csv(csv_path)
    raw = raw[raw["Quantity"] > 0]
    when = pd.to_datetime(raw["date"] + " " + raw["time"], format="%Y-%m-%d %H:%M")
    frame = pd.DataFrame(
        {
            "date": when.dt.date,
            "item": raw["article"].str.strip(),
            "minute": when.dt.hour * 60 + when.dt.minute,
            "qty": raw["Quantity"].astype(int),
            "price": raw["unit_price"]
            .str.replace("€", "", regex=False)
            .str.replace(",", ".", regex=False)
            .str.strip()
            .astype(float),
        }
    )
    prices = frame.groupby(["date", "item"])["price"].median().reset_index()
    return _per_day(frame), prices


def load_bread_basket(csv_path: Path) -> Demand:
    """S39 ``bakery_sales_revised.csv`` (M/D/Y; one row per unit) → demand."""
    raw = pd.read_csv(csv_path)
    when = pd.to_datetime(raw["date_time"], format="%m/%d/%Y %H:%M")
    frame = pd.DataFrame(
        {
            "date": when.dt.date,
            "item": raw["Item"].str.strip(),
            "minute": when.dt.hour * 60 + when.dt.minute,
            "qty": 1,
        }
    )
    return _per_day(frame)


def pick_french_items(demand: Demand, prices: pd.DataFrame, before: dt.date) -> list[SimItem]:
    """Pre-registered rule: in the 8 weeks before the window, items sold on ≥ 90% of open
    days, services excluded, top 12 by units. ₹ price = median € price × 90; cost 35%."""
    days = [d for d in demand if before - dt.timedelta(days=56) <= d < before]
    units: dict[str, int] = {}
    seen: dict[str, int] = {}
    for day in days:
        for item, d in demand[day].items():
            if d.demand > 0:
                units[item] = units.get(item, 0) + d.demand
                seen[item] = seen.get(item, 0) + 1
    regular = [i for i in units if seen[i] >= 0.9 * len(days) and i not in FRENCH_SERVICES]
    chosen = sorted(regular, key=lambda i: (-units[i], i))[:FRENCH_ITEMS]
    window = prices[(prices["date"] >= before - dt.timedelta(days=56)) & (prices["date"] < before)]
    median = window.groupby("item")["price"].median()
    items = []
    for name in chosen:
        price = round(float(median[name]) * EUR_TO_INR, 2)
        items.append(SimItem(name, name.title(), price, round(price * COST_SHARE, 2)))
    return items


def bread_basket_items() -> list[SimItem]:
    """The demo's 7 daily items and illustrative ₹ economics (demo.DEMO_ITEMS)."""
    from prepwise.demo import DEMO_ITEMS

    return [
        SimItem(
            i.source_name,
            i.name,
            i.unit_price,
            i.unit_cost,
            i.salvage_value,
            i.batch_size,
            i.min_display_qty,
        )
        for i in DEMO_ITEMS
    ]


@dataclass
class World:
    """What the replay needs per business: its spec, items and the dataset's demand."""

    spec: Spec
    items: list[SimItem]
    demand: Demand

    def day(self, sim_day: dt.date) -> dict[str, DayDemand] | None:
        """Demand on a simulated day, or None if the shop was closed (no sales at all)."""
        sales = self.demand.get(self.spec.dataset_day(sim_day))
        if not sales:
            return None
        return {i.source_name: sales.get(i.source_name, DayDemand(0, ())) for i in self.items}


def load_worlds(raw_dir: Path = ROOT / "data" / "raw") -> list[World]:
    french, prices = load_french_bakery(raw_dir / "french_bakery" / "Bakery sales.csv")
    basket = load_bread_basket(raw_dir / "s39" / "bakery_sales_revised.csv")
    worlds = []
    for spec in SPECS:
        if spec.dataset == "french_bakery":
            worlds.append(World(spec, pick_french_items(french, prices, spec.window_start), french))
        else:
            worlds.append(World(spec, bread_basket_items(), basket))
    return worlds


# ── the simulated Sheet ──────────────────────────────────────────────────────────────


def _col(letter: str) -> int:
    return ord(letter.upper()) - ord("A")


def _cell_range(a1: str) -> tuple[int, int, int, int]:
    """'Daily log'!C5:D9 → (first row, first col, last row, last col), 1-based rows."""
    ref = a1.split("!", 1)[1]
    first, _, last = ref.partition(":")
    last = last or first

    def split(cell: str) -> tuple[int, int]:
        letters = "".join(ch for ch in cell if ch.isalpha())
        return int(cell[len(letters) :]), _col(letters)

    (r1, c1), (r2, c2) = split(first), split(last)
    return r1, c1, r2, c2


@dataclass
class SimSheet:
    """The owner's Daily log, kept in memory and saved as JSON between replays."""

    rows: list[list[Any]] = field(default_factory=list)  # from FIRST_DATA_ROW
    banner: str = ""
    last_logged: str | None = None  # ISO date of the owner's last closing log
    pending_fixes: list[list[Any]] = field(default_factory=list)  # [row index, left]

    def read(self) -> list[list[Any]]:
        return [list(r) for r in self.rows]

    def write(self, data: Sequence[Mapping[str, Any]]) -> None:
        for update in data:
            if not update["range"].startswith(f"'{LOG_TAB}'!"):
                continue  # pragma: no cover - the pipeline only writes the log tab
            r1, c1, _, c2 = _cell_range(update["range"])
            if r1 == 1:
                self.banner = str(update["values"][0][0])
                continue
            for dr, values in enumerate(update["values"]):
                index = r1 + dr - FIRST_DATA_ROW
                while len(self.rows) <= index:
                    self.rows.append([None] * len(COL))
                row = self.rows[index]
                for dc, value in enumerate(values[: c2 - c1 + 1]):
                    row[c1 + dc] = None if value == "" else value

    def rows_for(self, day: dt.date) -> dict[str, int]:
        """Item name (lower case) → row index for the given date."""
        out: dict[str, int] = {}
        for index, row in enumerate(self.rows):
            if row[COL["date"]] in (day.isoformat(), _serial(day)) and row[COL["item"]]:
                out[str(row[COL["item"]]).lower()] = index
        return out

    def to_json(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> SimSheet:
        return cls(**data)


def _serial(day: dt.date) -> int:
    from prepwise.pipeline.sheet_log import SERIAL_EPOCH

    return (day - SERIAL_EPOCH).days


class SimSheets:
    """SheetsClient stand-in for the pipeline: sheet id 'synthetic:<code>' → SimSheet."""

    def __init__(self, sheets: dict[str, SimSheet]) -> None:
        self.sheets = sheets

    @staticmethod
    def sheet_id(code: str) -> str:
        return f"synthetic:{code}"

    def read_log(self, spreadsheet_id: str) -> list[list[Any]]:
        return self.sheets[spreadsheet_id.removeprefix("synthetic:")].read()

    def write_values(self, spreadsheet_id: str, data: list[dict[str, Any]]) -> None:
        self.sheets[spreadsheet_id.removeprefix("synthetic:")].write(data)


def load_sheets(codes: Iterable[str], state_dir: Path = STATE_DIR) -> dict[str, SimSheet]:
    out = {}
    for code in codes:
        path = state_dir / f"{code}.json"
        out[code] = (
            SimSheet.from_json(json.loads(path.read_text("utf-8"))) if path.exists() else SimSheet()
        )
    return out


def save_sheets(sheets: Mapping[str, SimSheet], state_dir: Path = STATE_DIR) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    for code, sheet in sheets.items():
        (state_dir / f"{code}.json").write_text(json.dumps(sheet.to_json()), encoding="utf-8")


# ── the simulated owner ──────────────────────────────────────────────────────────────


def rng_for(*key: object) -> np.random.Generator:
    """A generator fixed by its key, so a replay can stop and resume identically."""
    digest = hashlib.sha256("|".join(map(str, key)).encode()).digest()
    return np.random.default_rng(int.from_bytes(digest[:8], "little"))


def sell(
    made: int, demand: DayDemand, open_time: dt.time, close_time: dt.time
) -> tuple[int, dt.time | None]:
    """Leftover and sell-out time when ``made`` units meet the day's sales.

    The item sells out at the time of the Made-th sale; a time outside opening hours
    isn't recorded (the Sheet's check would drop it anyway)."""
    if demand.demand <= made:
        return made - demand.demand, None
    if made == 0:
        return 0, None
    minute = demand.sale_minutes[made - 1]
    sold_out = dt.time(minute // 60, minute % 60)
    return 0, (sold_out if open_time <= sold_out <= close_time else None)


def gut_feel(last_week_sold: int, buffer: float, noise: float) -> int:
    return max(math.ceil(last_week_sold * (1 + buffer) * noise), 1)


def round_up(qty: int, batch: int, minimum: int) -> int:
    return max(math.ceil(max(qty, minimum) / batch) * batch, minimum)


def _number(value: Any) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class OwnerDay:
    """What the owner did on one item-day (kept for the analysis' oracle check)."""

    item: str
    made: int
    demand: int
    followed: bool


def owner_day(
    world: World,
    sheet: SimSheet,
    day: dt.date,
    arm: str | None,
    model: OwnerModel,
    memory: Callable[[str, dt.date], int],
) -> list[OwnerDay]:
    """The owner's day: prep, sell, and log at closing. Returns what happened per item."""
    code = world.spec.code
    for index, left in sheet.pending_fixes:  # yesterday's typos, corrected today
        sheet.rows[index][COL["left"]] = left
    sheet.pending_fixes = []
    demand = world.day(day)
    rows = sheet.rows_for(day)
    if demand is None:  # closed: tick Closed on the day's rows (adding any missing)
        for item in world.items:
            index = _row(sheet, rows, day, item.name)
            sheet.rows[index][COL["closed"]] = True
        sheet.last_logged = day.isoformat()
        return []
    follows = arm == "treatment" and rng_for(code, day, "follow").random() < model.follow_prob
    done = []
    for item in world.items:
        index = _row(sheet, rows, day, item.name)
        row = sheet.rows[index]
        shown = _number(row[COL["rec"]])
        if follows and shown is not None:
            made, followed = shown, True
        else:
            noise = float(rng_for(code, day, item.name, "noise").lognormal(0, model.noise_sigma))
            made = round_up(
                gut_feel(memory(item.name, day), model.buffer, noise),
                item.batch_size,
                item.min_display_qty,
            )
            followed = False
        d = demand[item.source_name]
        left, sold_out = sell(made, d, world.spec.open_time, world.spec.close_time)
        row[COL["made"]] = made
        row[COL["closed"]] = False
        row[COL["soldout"]] = sold_out.strftime("%H:%M") if sold_out else None
        if rng_for(code, day, item.name, "typo").random() < model.typo_rate:
            row[COL["left"]] = made + 10  # rejected tonight (Left > Made)
            sheet.pending_fixes.append([index, left])
        else:
            row[COL["left"]] = left
        done.append(OwnerDay(item.name, made, d.demand, followed))
    sheet.last_logged = day.isoformat()
    return done


def _row(sheet: SimSheet, rows: dict[str, int], day: dt.date, name: str) -> int:
    """The row for (day, item); the owner adds one if Prepwise didn't write it."""
    index = rows.get(name.lower())
    if index is None:
        sheet.rows.append([day.isoformat(), name, None, None, None, None, False])
        index = len(sheet.rows) - 1
        rows[name.lower()] = index
    return index


def make_memory(world: World, sheet: SimSheet) -> Callable[[str, dt.date], int]:
    """What the owner remembers selling on the same weekday last week (sold = Made − Left,
    as logged). Before the simulation starts, the dataset's own sales stand in."""
    by_name = {i.name: i for i in world.items}

    def last_week(name: str, day: dt.date) -> int:
        for weeks in (1, 2):
            earlier = day - dt.timedelta(days=7 * weeks)
            if earlier < SIM_START:
                sales = world.demand.get(world.spec.dataset_day(earlier), {})
                if sales:
                    return sales.get(by_name[name].source_name, DayDemand(0, ())).demand
                continue
            index = sheet.rows_for(earlier).get(name.lower())
            if index is None:
                continue
            row = sheet.rows[index]
            made, left = _number(row[COL["made"]]), _number(row[COL["left"]])
            if made is not None and left is not None and left <= made:
                return made - left
        return 0

    return last_week


# ── database setup and the replay ────────────────────────────────────────────────────


def setup(conn: psycopg.Connection, worlds: Sequence[World]) -> dict[str, str]:
    """Create the SYNTHETIC businesses (status baseline), items and calendars.

    Returns code → owner token (for UAT through the owner view). Idempotent per code:
    an existing business is left as it is and gets no token.
    """
    tokens = {}
    for world in worlds:
        spec = world.spec
        exists = conn.execute("select 1 from businesses where code = %s", (spec.code,)).fetchone()
        if exists:
            continue
        business, token = create_business(
            conn,
            BusinessIn(
                code=spec.code,
                type="bakery",
                city=spec.city,
                open_time=spec.open_time,
                close_time=spec.close_time,
                is_synthetic=True,
            ),
        )
        upsert_items(
            conn,
            business,
            [
                ItemIn(
                    name=i.name,
                    unit_price=i.unit_price,
                    unit_cost=i.unit_cost,
                    salvage_value=i.salvage_value,
                    batch_size=i.batch_size,
                    min_display_qty=i.min_display_qty,
                )
                for i in world.items
            ],
        )
        conn.execute(
            "update businesses set status = 'baseline', sheet_id = %s where id = %s",
            (SimSheets.sheet_id(spec.code), business),
        )
        plan = plan_calendar(SWITCHBACK_START, SWITCHBACK_WEEKS, spec.seed)
        save_calendar(conn, business, plan, SIM_START - dt.timedelta(days=1))
        tokens[spec.code] = token
    return tokens


@dataclass
class ReplaySummary:
    days: int = 0
    runs_failed: int = 0
    owner_days: dict[str, list[OwnerDay]] = field(default_factory=dict)


def replay(
    conn: psycopg.Connection,
    worlds: Sequence[World],
    until: dt.date,
    model: OwnerModel = OwnerModel(),
    state_dir: Path = STATE_DIR,
) -> ReplaySummary:
    """Run the simulation from the day after the last logged day up to ``until``."""
    from prepwise.pipeline.run import RunOptions, run_pipeline

    until = min(until, SIM_END)
    codes = [w.spec.code for w in worlds]
    sheets = load_sheets(codes, state_dir)
    client = SimSheets(sheets)
    logged = [dt.date.fromisoformat(s.last_logged) for s in sheets.values() if s.last_logged]
    day = (min(logged) + dt.timedelta(days=1)) if logged else SIM_START
    summary = ReplaySummary()
    while day <= until:
        if day == SWITCHBACK_START:
            conn.execute(
                "update businesses set status = 'pilot' where code = any(%s) and is_synthetic",
                (codes,),
            )
        evening = dt.datetime.combine(day - dt.timedelta(days=1), EVENING_UTC, tzinfo=dt.UTC)
        result = run_pipeline(
            conn,
            client,
            None,
            None,
            RunOptions(codes=codes, target=day, synthetic=True, send_email=False),
            evening,
        )
        summary.runs_failed += sum(o.status != "success" for o in result.outcomes)
        arms = dict(
            conn.execute(
                """select b.code, ea.arm::text from experiment_assignments ea
                   join businesses b on b.id = ea.business_id
                   where b.code = any(%s) and ea.date = %s and b.status = 'pilot'""",
                (codes, day),
            ).fetchall()
        )
        for world in worlds:
            sheet = sheets[world.spec.code]
            if sheet.last_logged and dt.date.fromisoformat(sheet.last_logged) >= day:
                continue
            done = owner_day(
                world, sheet, day, arms.get(world.spec.code), model, make_memory(world, sheet)
            )
            summary.owner_days.setdefault(world.spec.code, []).extend(done)
        save_sheets(sheets, state_dir)
        summary.days += 1
        day += dt.timedelta(days=1)
    # The last evening: the owner fixes any typos, then the run ingests the final logs
    # (and plans a day nobody uses). Then the businesses end, so nothing runs them again.
    if until == SIM_END and summary.days:
        for sheet in sheets.values():
            for index, left in sheet.pending_fixes:
                sheet.rows[index][COL["left"]] = left
            sheet.pending_fixes = []
        evening = dt.datetime.combine(until, EVENING_UTC, tzinfo=dt.UTC)
        run_pipeline(
            conn,
            client,
            None,
            None,
            RunOptions(
                codes=codes,
                target=until + dt.timedelta(days=1),
                synthetic=True,
                send_email=False,
            ),
            evening,
        )
        save_sheets(sheets, state_dir)
        conn.execute(
            "update businesses set status = 'ended' where code = any(%s) and is_synthetic",
            (codes,),
        )
    return summary


def business_ids(conn: psycopg.Connection, codes: Sequence[str]) -> dict[str, uuid.UUID]:
    return dict(
        conn.execute(
            "select code, id from businesses where code = any(%s) and is_synthetic", (codes,)
        ).fetchall()
    )


# ── precision note (pre-registration) ────────────────────────────────────────────────


def gut_feel_money(world: World, model: OwnerModel = OwnerModel()) -> pd.DataFrame:
    """₹ lost per item-day if the owner used gut feel every switchback day (an A/A view,
    no Prepwise involved). One row per business-day: date, mean ₹ lost per item-day."""
    rows = []
    sold: dict[tuple[str, dt.date], int] = {}
    day = SIM_START - dt.timedelta(days=14)
    while day <= SIM_END:
        demand = world.day(day)
        if demand is not None:
            losses = []
            for item in world.items:
                d = demand[item.source_name]
                previous = sold.get((item.name, day - dt.timedelta(days=7)))
                if previous is None:
                    before = world.demand.get(world.spec.dataset_day(day - dt.timedelta(days=7)))
                    previous = (
                        before.get(item.source_name, DayDemand(0, ())).demand
                        if before
                        else d.demand
                    )
                noise = float(
                    rng_for(world.spec.code, day, item.name, "noise").lognormal(
                        0, model.noise_sigma
                    )
                )
                made = round_up(
                    gut_feel(previous, model.buffer, noise), item.batch_size, item.min_display_qty
                )
                left, _ = sell(made, d, world.spec.open_time, world.spec.close_time)
                sold[(item.name, day)] = made - left
                unmet = max(d.demand - made, 0)
                losses.append(
                    left * (item.unit_cost - item.salvage_value)
                    + unmet * (item.unit_price - item.unit_cost)
                )
            if day >= SWITCHBACK_START:
                rows.append(
                    {"code": world.spec.code, "date": day, "money_lost": float(np.mean(losses))}
                )
        day += dt.timedelta(days=1)
    return pd.DataFrame(rows)


def minimum_detectable_effect(
    worlds: Sequence[World], alpha: float = 0.10, power: float = 0.80
) -> dict[str, float]:
    """MDE of the difference in mean ₹ lost per item-day between arms, with business-days
    as the unit (half of the switchback days in each arm), from the gut-feel A/A view."""
    from scipy.stats import norm

    frame = pd.concat([gut_feel_money(w) for w in worlds])
    # Business-day means vary by business; the comparison is within business (each
    # business has both arms), so use the within-business spread.
    within = frame.groupby("code")["money_lost"].transform(lambda s: s - s.mean())
    sigma = float(within.std(ddof=1))
    n_per_arm = len(frame) / 2
    se = sigma * math.sqrt(2 / n_per_arm)
    mde = (norm.ppf(1 - alpha / 2) + norm.ppf(power)) * se
    level = float(frame["money_lost"].mean())
    return {
        "business_days": float(len(frame)),
        "mean_money_lost_per_item_day": level,
        "sd_within_business": sigma,
        "mde_rupees": mde,
        "mde_pct_of_mean": 100 * mde / level,
    }
