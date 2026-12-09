"""SYNTHETIC simulator: owner rules, the in-memory Sheet, and a short replay through the
real pipeline. All demand here is generated test input."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
import psycopg
import pytest

from prepwise import synthetic as syn
from prepwise.demo import DayDemand
from prepwise.sheets import COL

OPEN, CLOSE = dt.time(8), dt.time(17)


def tiny_world(code: str = "SYN-T", closed_weekday: int | None = None) -> syn.World:
    """Two items; demand 10–14 a day with sales every 30 minutes from 09:00."""
    spec = syn.Spec(code, "Test city", "test", dt.date(2020, 1, 6), OPEN, CLOSE, seed=99)
    items = [syn.SimItem("Bun", "Bun", 40, 14), syn.SimItem("Roll", "Roll", 30, 10, 0, 6, 6)]
    demand: syn.Demand = {}
    for k in range(-21, 50):
        day = spec.window_start + dt.timedelta(days=k)
        if day.weekday() == closed_weekday:
            continue
        n = 10 + (k % 5)
        minutes = tuple(540 + 30 * j for j in range(n))
        demand[day] = {"Bun": DayDemand(n, minutes), "Roll": DayDemand(n - 4, minutes[: n - 4])}
    return syn.World(spec, items, demand)


# ── units ────────────────────────────────────────────────────────────────────────────


def test_sell_and_gut_feel_rules() -> None:
    d = DayDemand(4, (540, 600, 660, 1200))
    assert syn.sell(6, d, OPEN, CLOSE) == (2, None)
    assert syn.sell(2, d, OPEN, CLOSE) == (0, dt.time(10, 0))
    assert syn.sell(0, d, OPEN, CLOSE) == (0, None)
    assert syn.sell(3, DayDemand(4, (540, 600, 1100, 1110)), OPEN, CLOSE) == (0, None)  # 18:20
    assert syn.gut_feel(20, 0.15, 1.0) == 23 and syn.gut_feel(0, 0.15, 1.0) == 1
    assert syn.round_up(7, 6, 6) == 12 and syn.round_up(0, 6, 6) == 6 and syn.round_up(5, 1, 0) == 5


def test_rng_is_fixed_by_key() -> None:
    a = syn.rng_for("SYN-T", dt.date(2026, 11, 9), "Bun").random()
    assert a == syn.rng_for("SYN-T", dt.date(2026, 11, 9), "Bun").random()
    assert a != syn.rng_for("SYN-T", dt.date(2026, 11, 10), "Bun").random()


def test_sim_sheet_applies_pipeline_writes() -> None:
    sheet = syn.SimSheet()
    sheet.write(
        [
            {"range": "'Daily log'!A1", "values": [["Prepwise · banner"]]},
            {
                "range": "'Daily log'!A3:G4",
                "values": [
                    ["2026-11-09", "Bun", 12, 12, "", "", False],
                    ["2026-11-09", "Roll", "", "", "", "", False],
                ],
            },
            {"range": "'Daily log'!C4:D4", "values": [[6, 6]]},
        ]
    )
    assert sheet.banner == "Prepwise · banner"
    assert sheet.read()[1][:4] == ["2026-11-09", "Roll", 6, 6]
    assert sheet.rows[0][COL["left"]] is None  # "" becomes a blank cell
    assert sheet.rows_for(dt.date(2026, 11, 9)) == {"bun": 0, "roll": 1}
    assert syn.SimSheet.from_json(sheet.to_json()) == sheet
    client = syn.SimSheets({"SYN-T": sheet})
    assert client.read_log(syn.SimSheets.sheet_id("SYN-T")) == sheet.read()


def test_owner_follows_on_treatment_days_and_fixes_typos() -> None:
    world = tiny_world()
    day = syn.SWITCHBACK_START
    sheet = syn.SimSheet(rows=[[day.isoformat(), "Bun", 13, 13, None, None, False]])
    always = syn.OwnerModel(follow_prob=1.0, typo_rate=1.0)
    done = syn.owner_day(world, sheet, day, "treatment", always, lambda _n, _d: 10)
    bun = {d.item: d for d in done}["Bun"]
    assert bun.followed and bun.made == 13
    roll = {d.item: d for d in done}["Roll"]  # no row from Prepwise: the owner adds one
    assert not roll.followed and roll.made >= 6 and len(sheet.rows) == 2
    assert sheet.rows[0][COL["left"]] == 23 and sheet.pending_fixes  # typo: Left > Made
    nxt = day + dt.timedelta(days=1)
    syn.owner_day(world, sheet, nxt, "control", syn.OwnerModel(typo_rate=0), lambda _n, _d: 10)
    true_left = max(13 - world.day(day)["Bun"].demand, 0)
    assert sheet.rows[0][COL["left"]] == true_left and sheet.pending_fixes == []
    assert sheet.last_logged == nxt.isoformat()


def test_closed_days_are_ticked() -> None:
    world = tiny_world(closed_weekday=2)
    wednesday = syn.SIM_START + dt.timedelta(days=2)
    sheet = syn.SimSheet()
    assert syn.owner_day(world, sheet, wednesday, None, syn.OwnerModel(), lambda *_: 5) == []
    assert [r[COL["closed"]] for r in sheet.rows] == [True, True]


def test_memory_uses_logged_sales_then_dataset() -> None:
    world = tiny_world()
    sheet = syn.SimSheet(rows=[[syn.SIM_START.isoformat(), "Bun", None, 15, 4, None, False]])
    memory = syn.make_memory(world, sheet)
    assert memory("Bun", syn.SIM_START + dt.timedelta(days=7)) == 11  # Made − Left
    assert (
        memory("Bun", syn.SIM_START)
        == world.demand[world.spec.dataset_day(syn.SIM_START - dt.timedelta(days=7))]["Bun"].demand
    )
    # Nothing logged last week: the owner thinks back two weeks (here: before the start).
    two_weeks = world.demand[world.spec.dataset_day(syn.SIM_START - dt.timedelta(days=7))]
    assert memory("Roll", syn.SIM_START + dt.timedelta(days=7)) == two_weeks["Roll"].demand
    assert memory("Roll", syn.SIM_START + dt.timedelta(days=21)) == 0  # nothing at all


def test_french_item_rule() -> None:
    before = dt.date(2021, 10, 4)
    demand: syn.Demand = {}
    for k in range(1, 57):
        day = before - dt.timedelta(days=k)
        sales = {"COUPE": DayDemand(50, ()), "BAGUETTE": DayDemand(30, ())}
        if k % 2:
            sales["ECLAIR"] = DayDemand(99, ())  # sold on half the days only
        sales["TARTE"] = DayDemand(2, ())
        demand[day] = sales
    prices = pd.DataFrame(
        {
            "date": [before - dt.timedelta(days=3)] * 2,
            "item": ["BAGUETTE", "TARTE"],
            "price": [0.9, 3.0],
        }
    )
    items = syn.pick_french_items(demand, prices, before)
    assert [i.name for i in items] == ["Baguette", "Tarte"]  # no service, no 50%-day item
    assert items[0].unit_price == 81.0 and items[0].unit_cost == pytest.approx(28.35)


def test_precision_note_from_gut_feel_only() -> None:
    note = syn.minimum_detectable_effect([tiny_world()])
    assert note["business_days"] == 28 and note["mde_rupees"] > 0
    frame = syn.gut_feel_money(tiny_world())
    assert frame["date"].min() == syn.SWITCHBACK_START and frame["date"].max() == syn.SIM_END


# ── replay through the real pipeline ─────────────────────────────────────────────────


@pytest.mark.db
def test_replay_runs_the_pipeline_and_stays_synthetic(
    conn: psycopg.Connection, tmp_path: Path
) -> None:
    world = tiny_world()
    tokens = syn.setup(conn, [world])
    assert list(tokens) == ["SYN-T"] and syn.setup(conn, [world]) == {}  # idempotent
    status, sheet_id, is_syn = conn.execute(
        "select status::text, sheet_id, is_synthetic from businesses where code = 'SYN-T'"
    ).fetchone()
    assert (status, sheet_id, is_syn) == ("baseline", "synthetic:SYN-T", True)
    plan = conn.execute("select count(*), min(date) from experiment_assignments").fetchone()
    assert plan == (28, syn.SWITCHBACK_START)

    first = syn.replay(conn, [world], syn.SIM_START + dt.timedelta(days=6), state_dir=tmp_path)
    assert first.days == 7 and first.runs_failed == 0
    resumed = syn.replay(
        conn, [world], syn.SWITCHBACK_START + dt.timedelta(days=4), state_dir=tmp_path
    )
    assert resumed.days == 12  # picks up where the saved Sheet left off

    logs = conn.execute(
        "select count(*), bool_and(is_synthetic), min(source::text), max(log_date) from daily_logs"
    ).fetchone()
    assert logs[1] is True and logs[2] == "synthetic"
    assert logs[3] == syn.SWITCHBACK_START + dt.timedelta(days=3)  # last day not ingested yet
    assert conn.execute("select status::text from businesses").fetchone()[0] == "pilot"
    followed = conn.execute(
        """select count(*) from core_item_day
           where arm = 'treatment' and made_qty = recommended_qty"""
    ).fetchone()[0]
    treated = conn.execute("select count(*) from core_item_day where arm = 'treatment'").fetchone()[
        0
    ]
    assert treated == 0 or followed > 0
    # The real nightly run never serves a synthetic business.
    from prepwise.pipeline.run import RunOptions, run_pipeline

    real = run_pipeline(conn, None, None, None, RunOptions(force=True))
    assert real.outcomes == []
