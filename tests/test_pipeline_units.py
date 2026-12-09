"""Pipeline pieces that need no database. All data here is generated test input."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any
from urllib.parse import unquote

import numpy as np
import pandas as pd
import pytest
from pydantic import SecretStr

from prepwise.pipeline import notify
from prepwise.pipeline.experiment import plan_calendar
from prepwise.pipeline.forecast import (
    ETS_MODEL,
    NEW_ITEM_MODEL,
    ItemForecast,
    build_panel,
    forecast_business,
)
from prepwise.pipeline.recommend import ItemFacts, quantity, reason, weekday_effect
from prepwise.pipeline.run import target_date_for
from prepwise.pipeline.sheet_log import (
    SERIAL_EPOCH,
    BadCell,
    CleanLog,
    jump_warnings,
    missing_day_warnings,
    parse_count,
    parse_date,
    parse_log,
    parse_tick,
    parse_time,
)
from prepwise.pipeline.writeback import RecLine, banner, writeback_updates

BUN, ROLL = uuid.uuid4(), uuid.uuid4()
ITEMS = {"bun": BUN, "roll": ROLL}
OPEN, CLOSE = dt.time(8), dt.time(20)
DAY = dt.date(2026, 12, 7)


def serial(day: dt.date) -> int:
    return (day - SERIAL_EPOCH).days


def row(day: Any, item: Any, made: Any = "", left: Any = "", sold: Any = "", closed: Any = False):
    return [day, item, "", made, left, sold, closed]


# ── cell parsing ─────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (serial(DAY), DAY),
        (float(serial(DAY)) + 0.5, DAY),
        ("2026-12-07", DAY),
        ("07-Dec-26", DAY),
        ("07/12/2026", DAY),
        (None, None),
    ],
)
def test_parse_date(value: Any, expected: dt.date | None) -> None:
    assert parse_date(value) == expected


@pytest.mark.parametrize("value", ["tomorrow", True])
def test_parse_date_rejects(value: Any) -> None:
    with pytest.raises(BadCell):
        parse_date(value)


@pytest.mark.parametrize(("value", "expected"), [(12, 12), (12.0, 12), ("1,200", 1200), (-3, -3)])
def test_parse_count(value: Any, expected: int) -> None:
    assert parse_count(value) == expected


@pytest.mark.parametrize("value", [1.5, "two", "2.5", False])
def test_parse_count_rejects(value: Any) -> None:
    with pytest.raises(BadCell):
        parse_count(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(14 / 24 + 10 / 1440, dt.time(14, 10)), ("9:05", dt.time(9, 5)), ("14.30", dt.time(14, 30))],
)
def test_parse_time(value: Any, expected: dt.time) -> None:
    assert parse_time(value) == expected


@pytest.mark.parametrize("value", ["noon", "25:00", True])
def test_parse_time_rejects(value: Any) -> None:
    with pytest.raises(BadCell):
        parse_time(value)


def test_parse_tick() -> None:
    assert parse_tick(True) and parse_tick("TRUE") and not parse_tick(None)
    assert not parse_tick(False) and not parse_tick("no")


# ── parse_log and data-quality rules (TC-16.1, TC-16.2, TC-16.3) ────────────────────


def test_parse_log_keeps_good_rows_and_flags_bad_ones() -> None:
    d = serial(DAY)
    rows = [
        row(d, "Bun", 20, 2),  # good
        row(d, "Roll", 10, 0, 14 / 24),  # sold out at 14:00
        row(d, "Cake", 5, 1),  # unknown item
        row(d - 1, "Bun", 10, 12),  # left > made
        row(d - 1, "Roll", -1, 0),  # negative
        row(d, "Bun", 20, 3),  # duplicate
        row(d - 2, "Bun", "", 3),  # made missing
        row(d - 2, "Roll", "ten", 1),  # bad value
        row("", "Bun", 1, 1),  # missing date
        row(d - 3, "Bun", 10, 2, 22 / 24),  # sold out outside hours → time dropped
        row(d - 3, "Roll", 10, 2, 12 / 24),  # sold out with leftover → time dropped
        row(d - 4, "Bun", 10),  # Left blank: not logged yet, no issue
        row(d - 5, "Bun", closed=True),  # closed day
        row("", "", closed=False),  # blank row with an unticked box
        row(d + 1, "Bun", 30),  # Prepwise's row for tomorrow: ignored
    ]
    parsed = parse_log(rows, ITEMS, DAY, OPEN, CLOSE)
    rules = [i.rule for i in parsed.issues]
    assert rules == [
        "unknown_item",
        "left_over_more_than_made",
        "negative_value",
        "duplicate_row",
        "made_missing",
        "bad_value",
        "bad_value",
        "sold_out_outside_hours",
        "sold_out_with_leftover",
    ]
    assert parsed.rejected == 7  # every failure, not the two warnings
    assert all(i.item for i in parsed.issues)
    kept = {(x.item, x.log_date): x for x in parsed.logs}
    assert set(kept) == {
        ("Bun", DAY),
        ("Roll", DAY),
        ("Bun", DAY - dt.timedelta(days=3)),
        ("Roll", DAY - dt.timedelta(days=3)),
    }
    assert kept["Roll", DAY].sold_out_at == dt.time(14)
    assert kept["Bun", DAY - dt.timedelta(days=3)].sold_out_at is None
    assert parsed.closed_days == {DAY - dt.timedelta(days=5)}
    assert parsed.open_days == {DAY, DAY - dt.timedelta(days=3)}
    assert parsed.issues[1].as_json()["log_date"] == (DAY - dt.timedelta(days=1)).isoformat()


def test_jump_warnings_flag_but_keep() -> None:
    logs = [
        CleanLog(BUN, "Bun", DAY, 60, 0, None),
        CleanLog(ROLL, "Roll", DAY, 2, 0, None),
        CleanLog(uuid.uuid4(), "New", DAY, 50, 0, None),
    ]
    issues = jump_warnings(logs, {BUN: 10.0, ROLL: 20.0})
    assert [(i.rule, i.item) for i in issues] == [("sudden_jump", "Bun"), ("sudden_jump", "Roll")]
    assert jump_warnings(logs, {BUN: 1.0}) == []  # too small to judge


def test_missing_day_warnings() -> None:
    first = DAY - dt.timedelta(days=10)
    logged = {DAY - dt.timedelta(days=k): 2 for k in range(7)}
    logged[DAY - dt.timedelta(days=1)] = 1
    del logged[DAY - dt.timedelta(days=2)]
    closed = {DAY - dt.timedelta(days=3)}
    del logged[DAY - dt.timedelta(days=3)]
    issues = missing_day_warnings(logged, closed, 2, first, DAY)
    assert [(i.log_date, i.detail) for i in issues] == [
        (DAY - dt.timedelta(days=2), "2 of 2 items not logged"),
        (DAY - dt.timedelta(days=1), "1 of 2 items not logged"),
    ]
    assert missing_day_warnings({}, set(), 2, None, DAY) == []
    # Nothing before the first logged day.
    assert len(missing_day_warnings({}, set(), 2, DAY, DAY)) == 1


# ── forecasting ──────────────────────────────────────────────────────────────────────


def _history(days: int, item: uuid.UUID, start: dt.date, level: float = 20.0) -> pd.DataFrame:
    dates = [start + dt.timedelta(days=k) for k in range(days)]
    rng = np.random.default_rng(3)
    demand = [level * (1.6 if d.weekday() >= 5 else 1.0) + rng.normal(0, 1) for d in dates]
    return pd.DataFrame({"item_id": item, "log_date": dates, "demand": demand})


def test_build_panel_marks_closed_and_missing_days() -> None:
    hist = _history(5, BUN, DAY - dt.timedelta(days=6))
    hist = hist[hist["log_date"] != DAY - dt.timedelta(days=4)]
    panel = build_panel(hist, DAY, {DAY - dt.timedelta(days=5)})
    assert len(panel) == 7
    assert panel["demand"].isna().sum() == 4  # 1 closed, 1 missing, 2 not logged yet
    assert build_panel(hist.iloc[0:0], DAY, set()).empty


def test_forecast_uses_ets_for_mature_items_and_last_week_for_new_ones() -> None:
    target = DAY + dt.timedelta(days=1)  # a Tuesday
    hist = pd.concat(
        [
            _history(56, BUN, DAY - dt.timedelta(days=55)),
            _history(8, ROLL, DAY - dt.timedelta(days=7), level=5.0),
        ]
    )
    panel = build_panel(hist, DAY, set())
    out = forecast_business(panel, target, {BUN: 0.65, ROLL: 0.9})
    bun, roll = out[BUN], out[ROLL]
    assert bun.model == ETS_MODEL and not bun.is_new and bun.history_days == 56
    assert bun.point == pytest.approx(20, abs=3)
    assert bun.quantile is not None and bun.quantile > bun.point  # cr 0.65 > median error
    assert bun.p10 is not None and bun.p90 is not None and bun.p10 <= bun.p50 <= bun.p90
    assert roll.model == NEW_ITEM_MODEL and roll.is_new
    last_tuesday = hist[(hist["item_id"] == ROLL) & (hist["log_date"] == DAY - dt.timedelta(6))]
    assert roll.point == pytest.approx(float(last_tuesday["demand"].iloc[0]))
    assert forecast_business(build_panel(hist.iloc[0:0], DAY, set()), target, {}) == {}
    with pytest.raises(ValueError, match="target"):
        forecast_business(panel, DAY, {BUN: 0.65, ROLL: 0.9})


def test_new_item_without_same_weekday_uses_mean() -> None:
    hist = _history(3, ROLL, DAY - dt.timedelta(days=2), level=4.0)
    out = forecast_business(build_panel(hist, DAY, set()), DAY + dt.timedelta(1), {ROLL: 0.5})
    assert out[ROLL].point == pytest.approx(hist["demand"].mean())


# ── quantity and reason (TC-7.1, TC-7.2, TC-10.1, TC-10.2) ───────────────────────────


def _fc(point: float | None, quantile: float | None, model: str = ETS_MODEL) -> ItemForecast:
    return ItemForecast(BUN, model, 30, point, quantile)


@pytest.mark.parametrize(
    ("raw", "batch", "minimum", "expected"),
    [(17, 12, 0, 12), (18, 12, 0, 24), (0, 1, 0, 1), (0, 12, 0, 12), (0, 1, 5, 5), (None, 6, 0, 6)],
)
def test_quantity(raw: float | None, batch: int, minimum: int, expected: int) -> None:
    assert quantity(_fc(raw, raw), batch, minimum) == expected


def test_higher_critical_ratio_gives_higher_quantity() -> None:
    """TC-7.1 end to end: same history, critical ratios 0.5 and 0.9."""
    target = DAY + dt.timedelta(days=1)
    hist = pd.concat(
        [
            _history(56, BUN, DAY - dt.timedelta(days=55)),
            _history(56, ROLL, DAY - dt.timedelta(days=55)),
        ]
    )
    out = forecast_business(build_panel(hist, DAY, set()), target, {BUN: 0.5, ROLL: 0.9})
    assert quantity(out[ROLL], 1, 0) > quantity(out[BUN], 1, 0)


def _facts(sell_outs: int = 0, weekend_boost: float = 1.0) -> ItemFacts:
    dates = pd.date_range(DAY - dt.timedelta(days=27), DAY)
    demand = pd.Series([10 * (weekend_boost if d.dayofweek >= 5 else 1) for d in dates], dates)
    return ItemFacts(demand, sell_outs)


def test_reasons() -> None:
    saturday = dt.date(2026, 12, 12)
    assert reason(_fc(None, None), _facts(), saturday, None).startswith("New item: no sales")
    new = ItemForecast(BUN, NEW_ITEM_MODEL, 6, 10, 10)
    assert reason(new, _facts(), saturday, None) == "New item (6 days): using last Saturday"
    assert reason(_fc(10, 12), _facts(3), saturday, None) == "Sold out 3 times last week"
    assert reason(_fc(10, 12), _facts(), saturday, "Diwali") == "Diwali: check if you need extra"
    assert reason(_fc(10, 12), _facts(weekend_boost=1.6), saturday, None) == (
        "Saturday: usually +40%"
    )
    monday = dt.date(2026, 12, 14)
    # Monday is ~15% below the average day: under the 20% bar, so no weekday claim.
    assert reason(_fc(10, 12), _facts(weekend_boost=1.6), monday, None) == (
        "Based on your recent Mondays"
    )
    assert reason(_fc(10, 12), _facts(weekend_boost=0.5), saturday, None) == (
        "Saturday: usually −40%"
    )
    assert reason(_fc(10, 12), _facts(), saturday, None) == "Based on your recent Saturdays"
    long_name = "A very long festival name that goes on and on and on forever"
    assert len(reason(_fc(10, 12), _facts(), saturday, long_name)) <= 60


def test_weekday_effect_needs_data() -> None:
    assert weekday_effect(pd.Series(dtype=float), DAY) is None
    assert weekday_effect(_facts().demand.iloc[-3:], DAY) is None


# ── experiment calendar (TC-15.1) ────────────────────────────────────────────────────


@pytest.mark.parametrize("weeks", [4, 5])
def test_plan_is_balanced_by_weekday_and_reproducible(weeks: int) -> None:
    start = dt.date(2027, 1, 4)
    plan = plan_calendar(start, weeks, seed=7)
    assert len(plan) == 7 * weeks and plan == plan_calendar(start, weeks, seed=7)
    for weekday in range(7):
        arms = [a.arm for a in plan if a.date.weekday() == (start.weekday() + weekday) % 7]
        assert abs(arms.count("treatment") - arms.count("control")) <= weeks % 2
    assert plan != plan_calendar(start, weeks, seed=8)
    assert {a.block_id for a in plan} == set(range(1, weeks + 1))
    with pytest.raises(ValueError, match="2 weeks"):
        plan_calendar(start, 1, seed=1)


# ── write-back (TC-6.1, TC-6.2) ──────────────────────────────────────────────────────


def test_writeback_treatment_updates_and_appends() -> None:
    target = DAY + dt.timedelta(days=1)
    rows = [
        row(serial(DAY), "Bun", 20, 2),
        row(serial(target), "Bun", 10, ""),  # tomorrow's row, not logged
        row(serial(target), "Roll", 10, 3),  # already logged: left alone
        row("", "", closed=False),
    ]
    lines = [RecLine("Bun", 24, "r"), RecLine("Roll", 12, "r"), RecLine("Cake", 6, "r")]
    data = writeback_updates(rows, "P1", target, "treatment", lines)
    assert data[0]["values"][0][0] == banner("P1", target, "treatment")
    assert {"range": "'Daily log'!C4:D4", "values": [[24, 24]]} in data
    assert data[-1] == {
        "range": "'Daily log'!A6:G6",
        "values": [[target.isoformat(), "Cake", 6, 6, "", "", False]],
    }
    assert len(data) == 3


def test_writeback_control_hides_numbers() -> None:
    target = DAY + dt.timedelta(days=1)
    data = writeback_updates([], "P1", target, "control", [RecLine("Bun", 24, "r")])
    assert "prep as usual" in data[0]["values"][0][0]
    assert data[1] == {
        "range": "'Daily log'!A3:G3",
        "values": [[target.isoformat(), "Bun", "", "", "", "", False]],
    }
    assert "not updated" in banner("P1", target, None)


# ── notifications ───────────────────────────────────────────────────────────────────


def test_digest_and_whatsapp_text() -> None:
    target = DAY + dt.timedelta(days=1)
    entries = [
        notify.BusinessList("P1", target, "treatment", [RecLine("Bun <b>", 24, "Saturday & co")]),
        notify.BusinessList("P2", target, "control", [RecLine("Roll", 12, "r")]),
    ]
    subject, text, body = notify.digest(entries, warnings=3)
    assert subject == f"Prepwise lists for {target:%a %d %b}"
    assert "Bun <b>: 24" in text and "3 data-quality warnings" in text
    assert "&lt;b&gt;" in body and "Saturday &amp; co" in body and "<b>" in body
    link = notify.whatsapp_link(notify.whatsapp_text(entries[0]))
    assert link.startswith("https://wa.me/?text=") and "Bun <b>: 24" in unquote(link)
    assert "prep as usual" in notify.whatsapp_text(entries[1])
    assert notify.digest(entries[:1], 0)[1].endswith("No data warnings.")


def test_failure_alert_names_business_and_step() -> None:
    subject, text, body = notify.failure_alert("run-1", [("P1", "read_sheet", "SheetsError")])
    assert "1 business" in subject
    assert "P1: failed at step 'read_sheet' (SheetsError)" in text and "run-1" in body


class FakeResponse:
    def __init__(self, status: int) -> None:
        self.status_code = status


def test_brevo_mailer(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_post(url: str, json: dict[str, Any], headers: dict[str, str], timeout: float):
        seen.update(url=url, payload=json, key=headers["api-key"], timeout=timeout)
        return FakeResponse(201)

    monkeypatch.setattr("requests.post", fake_post)
    mailer = notify.BrevoMailer(SecretStr("xkeysib-1"), "from@x.com", 3.0)
    mailer.send("to@x.com", "S", "T", "<p>H</p>")
    assert mailer.sent == 1 and seen["key"] == "xkeysib-1" and seen["url"] == notify.BREVO_SEND
    assert seen["payload"]["to"] == [{"email": "to@x.com"}]
    assert seen["payload"]["sender"] == {"name": "Prepwise", "email": "from@x.com"}

    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse(401))
    with pytest.raises(notify.NotifyError, match="HTTP 401") as err:
        mailer.send("to@x.com", "S", "T", "H")
    assert "xkeysib" not in str(err.value)

    import requests

    def boom(*a: object, **k: object) -> None:
        raise requests.Timeout("secret-host")

    monkeypatch.setattr("requests.post", boom)
    with pytest.raises(notify.NotifyError, match=r"unreachable \(Timeout\)"):
        mailer.send("to@x.com", "S", "T", "H")


# ── target date ─────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("utc", "expected"),
    [
        (dt.datetime(2026, 12, 9, 17, 0, tzinfo=dt.UTC), dt.date(2026, 12, 10)),  # 22:30 IST
        (dt.datetime(2026, 12, 9, 23, 30, tzinfo=dt.UTC), dt.date(2026, 12, 10)),  # 05:00 IST
    ],
)
def test_target_date_for(utc: dt.datetime, expected: dt.date) -> None:
    assert target_date_for(utc, "Asia/Kolkata") == expected
