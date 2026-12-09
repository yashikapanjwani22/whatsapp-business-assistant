"""The nightly run end to end against real Postgres, with a fake Sheet and mailer.

All businesses, items and Sheet rows here are generated test input.
"""

from __future__ import annotations

import datetime as dt
import time
import uuid
from typing import Any

import numpy as np
import psycopg
import pytest

from prepwise.onboarding import BusinessIn, ItemIn, create_business, upsert_items
from prepwise.pipeline import store
from prepwise.pipeline.experiment import plan_calendar, save_calendar
from prepwise.pipeline.notify import NotifyError
from prepwise.pipeline.run import RunOptions, run_pipeline
from prepwise.pipeline.sheet_log import SERIAL_EPOCH
from prepwise.sheets import SheetsError

pytestmark = pytest.mark.db

TARGET = dt.date(2026, 12, 10)  # a Thursday
NIGHT = dt.datetime(2026, 12, 9, 17, 0, tzinfo=dt.UTC)  # 22:30 in India → target 10 Dec


class FakeSheets:
    def __init__(self) -> None:
        self.logs: dict[str, list[list[Any]]] = {}
        self.writes: dict[str, list[list[dict[str, Any]]]] = {}
        self.broken: set[str] = set()

    def read_log(self, spreadsheet_id: str) -> list[list[Any]]:
        if spreadsheet_id in self.broken:
            raise SheetsError("Sheets API 403 PERMISSION_DENIED")
        return [list(r) for r in self.logs.get(spreadsheet_id, [])]

    def write_values(self, spreadsheet_id: str, data: list[dict[str, Any]]) -> None:
        self.writes.setdefault(spreadsheet_id, []).append(data)


class FakeMailer:
    def __init__(self, fail: bool = False) -> None:
        self.sent: list[tuple[str, str, str]] = []
        self.fail = fail

    def send(self, to: str, subject: str, text: str, html_body: str) -> None:
        if self.fail:
            raise NotifyError("Brevo send failed (HTTP 500)")
        self.sent.append((to, subject, text))


def _serial(day: dt.date) -> int:
    return (day - SERIAL_EPOCH).days


def make_business(
    conn: psycopg.Connection,
    code: str,
    items: list[str],
    status: str = "baseline",
    sheet: bool = True,
    is_demo: bool = False,
) -> uuid.UUID:
    business, _ = create_business(
        conn,
        BusinessIn(
            code=code,
            type="bakery",
            city="Pune",
            open_time=dt.time(8),
            close_time=dt.time(20),
            is_demo=is_demo,
        ),
    )
    upsert_items(
        conn,
        business,
        [ItemIn(name=n, unit_price=40, unit_cost=14, salvage_value=0, batch_size=1) for n in items],
    )
    conn.execute(
        "update businesses set status = %s, sheet_id = %s where id = %s",
        (status, f"sheet-{code}" if sheet else None, business),
    )
    return business


def sheet_rows(items: list[str], days: int, seed: int = 1, end: dt.date = TARGET) -> list[list]:
    """Logged rows for the ``days`` days before ``end``, weekly pattern, some sell-outs."""
    rng = np.random.default_rng(seed)
    rows = []
    for k in range(days, 0, -1):
        day = end - dt.timedelta(days=k)
        for i, name in enumerate(items):
            demand = int(rng.poisson((12 + 3 * i) * (1.5 if day.weekday() >= 5 else 1.0)))
            made = 15 + 3 * i
            left = max(made - demand, 0)
            sold_out = 15 / 24 if left == 0 else ""
            rows.append([_serial(day), name, "", made, left, sold_out, False])
    return rows


def count(conn: psycopg.Connection, table: str, business: uuid.UUID | None = None) -> int:
    if table in ("daily_logs", "events", "business_days") and business:
        q = f"select count(*) from {table} where business_id = %s"  # noqa: S608 - fixed names
        return conn.execute(q, (business,)).fetchone()[0]
    return conn.execute(f"select count(*) from {table}").fetchone()[0]  # noqa: S608


def snapshot(conn: psycopg.Connection) -> list[Any]:
    """Everything a re-run must leave unchanged (TC-14.1)."""
    return [
        conn.execute(
            "select item_id, log_date, made_qty, leftover_qty, sold_out_at from daily_logs "
            "order by 1, 2"
        ).fetchall(),
        conn.execute(
            "select item_id, log_date, demand_est from demand_estimates order by 1, 2"
        ).fetchall(),
        conn.execute(
            "select item_id, target_date, arm, recommended_qty, critical_ratio, reason_text "
            "from recommendations order by 1, 2"
        ).fetchall(),
        conn.execute(
            "select business_id, day, is_open from business_days order by 1, 2"
        ).fetchall(),
        conn.execute("select business_id, name, props from events order by 1, 3::text").fetchall(),
    ]


def test_full_run_ingests_forecasts_writes_back_and_emails(conn: psycopg.Connection) -> None:
    items = ["Bun", "Croissant", "Rusk"]
    business = make_business(conn, "P1-bakery-pune", items)
    sheets, mailer = FakeSheets(), FakeMailer()
    rows = sheet_rows(items, 28)
    rows.append([_serial(TARGET - dt.timedelta(days=1)), "Cake", "", 5, 1, "", False])  # unknown
    sheets.logs["sheet-P1-bakery-pune"] = rows

    summary = run_pipeline(conn, sheets, mailer, "admin@example.com", RunOptions(), NIGHT)

    assert summary.status == "success"
    (outcome,) = summary.outcomes
    assert outcome.target == TARGET and outcome.arm == "control"  # baseline: prep as usual
    assert outcome.rows_ingested == 28 * 3 and outcome.rows_rejected == 1
    assert [i.rule for i in outcome.issues] == ["unknown_item"]
    assert count(conn, "daily_logs", business) == 84
    assert count(conn, "demand_estimates") == 84
    # A sell-out at 15:00 on an 08:00–20:00 day scales sales by 12/7 (TC-5.1 rule).
    ratio = conn.execute(
        """select min(de.demand_est / d.sold_qty) from demand_estimates de
           join daily_logs d using (item_id, log_date)
           where d.sold_out_at is not null and d.sold_qty > 0"""
    ).fetchone()[0]
    assert float(ratio) == pytest.approx(12 / 7, abs=0.01)
    recs = conn.execute(
        "select recommended_qty, reason_text, arm from recommendations where target_date = %s",
        (TARGET,),
    ).fetchall()
    assert len(recs) == 3 and all(q >= 1 and len(r) <= 60 and a == "control" for q, r, a in recs)
    models = {r[0] for r in conn.execute("select model from forecasts").fetchall()}
    assert models == {"auto_ets"}
    assert count(conn, "events", business) == 28  # one log_submitted per new date
    # Control day: Sheet rows appended for tomorrow with the numbers hidden.
    (write,) = sheets.writes["sheet-P1-bakery-pune"]
    assert "prep as usual" in write[0]["values"][0][0]
    assert all(r[2] == "" for r in write[-1]["values"]) and len(write[-1]["values"]) == 3
    # One digest email to the product owner.
    ((to, subject, text),) = mailer.sent
    assert to == "admin@example.com" and "Thu 10 Dec" in subject and "wa.me" in text
    run = conn.execute(
        "select status, rows_ingested, rows_rejected, stats, target_date from pipeline_runs"
    ).fetchone()
    assert run[0] == "success" and run[1:3] == (84, 1) and run[4] == TARGET
    assert run[3] == {
        "sheet_reads": 1,
        "sheet_writes": 1,
        "businesses_success": 1,
        "emails_sent": 1,
    }


def test_rerun_is_idempotent(conn: psycopg.Connection) -> None:
    """TC-14.1 and TC-4.3: the same date twice leaves the database identical."""
    items = ["Bun", "Roll"]
    make_business(conn, "P1-bakery-pune", items)
    sheets = FakeSheets()
    sheets.logs["sheet-P1-bakery-pune"] = sheet_rows(items, 20)
    run_pipeline(conn, sheets, None, None, RunOptions(), NIGHT)
    before = snapshot(conn)
    second = run_pipeline(conn, sheets, None, None, RunOptions(force=True), NIGHT)
    assert second.outcomes[0].rows_ingested == 0
    assert snapshot(conn) == before


def test_treatment_day_shows_numbers_and_new_items_fall_back(conn: psycopg.Connection) -> None:
    items = ["Bun", "Roll"]
    business = make_business(conn, "P1-bakery-pune", [*items, "Brand new"], status="pilot")
    conn.execute(
        "insert into experiment_assignments (business_id, date, arm, block_id) "
        "values (%s, %s, 'treatment', 1)",
        (business, TARGET),
    )
    sheets = FakeSheets()
    sheets.logs["sheet-P1-bakery-pune"] = sheet_rows(items, 20)
    summary = run_pipeline(conn, sheets, None, None, RunOptions(), NIGHT)
    (outcome,) = summary.outcomes
    assert outcome.arm == "treatment"
    lines = {line.item: line for line in outcome.lines}
    assert lines["Brand new"].reason.startswith("New item: no sales yet")
    assert lines["Brand new"].qty == 1  # never 0 for an active item
    write = sheets.writes["sheet-P1-bakery-pune"][0]
    assert "use Prepwise numbers" in write[0]["values"][0][0]
    shown = {r[1]: r[2] for r in write[-1]["values"]}
    assert shown["Bun"] == lines["Bun"].qty and shown["Bun"] >= 1


def test_pilot_day_without_plan_is_control_with_warning(conn: psycopg.Connection) -> None:
    make_business(conn, "P1-bakery-pune", ["Bun"], status="pilot")
    sheets = FakeSheets()
    sheets.logs["sheet-P1-bakery-pune"] = sheet_rows(["Bun"], 15)
    (outcome,) = run_pipeline(conn, sheets, None, None, RunOptions(), NIGHT).outcomes
    assert outcome.arm == "control"
    assert "no_experiment_arm" in [i.rule for i in outcome.issues]


def test_one_business_failing_does_not_block_others(conn: psycopg.Connection) -> None:
    """TC-14.3, TC-17.1, TC-9.2."""
    make_business(conn, "P1-bakery-pune", ["Bun"])
    broken = make_business(conn, "P2-cafe-pune", ["Tea cake"])
    sheets, mailer = FakeSheets(), FakeMailer()
    sheets.logs["sheet-P1-bakery-pune"] = sheet_rows(["Bun"], 15)
    sheets.broken.add("sheet-P2-cafe-pune")
    summary = run_pipeline(conn, sheets, mailer, "admin@example.com", RunOptions(), NIGHT)
    assert summary.status == "partial"
    by_code = {o.code: o for o in summary.outcomes}
    assert by_code["P1-bakery-pune"].status == "success"
    failed = by_code["P2-cafe-pune"]
    assert failed.status == "failed" and failed.step == "read_sheet"
    assert failed.error == "SheetsError: Sheets API 403 PERMISSION_DENIED"
    # The broken Sheet gets the "not updated" banner (best effort) …
    (banner_write,) = sheets.writes["sheet-P2-cafe-pune"]
    assert "not updated" in banner_write[0]["values"][0][0]
    # … the admin gets the digest for P1 and an alert naming P2 and the step.
    subjects = [s for _, s, _ in mailer.sent]
    assert len(subjects) == 2 and "failed for 1 business" in subjects[1]
    assert "P2-cafe-pune: failed at step 'read_sheet'" in mailer.sent[1][2]
    status = conn.execute(
        "select status, step from run_businesses where business_id = %s", (broken,)
    ).fetchone()
    assert status == ("failed", "read_sheet")


def test_catch_up_skips_done_businesses(conn: psycopg.Connection) -> None:
    make_business(conn, "P1-bakery-pune", ["Bun"])
    sheets = FakeSheets()
    sheets.logs["sheet-P1-bakery-pune"] = sheet_rows(["Bun"], 15)
    run_pipeline(conn, sheets, None, None, RunOptions(), NIGHT)
    morning = dt.datetime(2026, 12, 9, 23, 30, tzinfo=dt.UTC)  # 05:00 IST on the 10th
    summary = run_pipeline(conn, sheets, None, None, RunOptions(), morning)
    assert [(o.status, o.target) for o in summary.outcomes] == [("skipped", TARGET)]
    assert len(sheets.writes["sheet-P1-bakery-pune"]) == 1


def test_run_lock_makes_second_run_exit(conn: psycopg.Connection) -> None:
    """TC-17.2, plus a stale lock from a killed job is released."""
    conn.execute("insert into pipeline_runs (status) values ('running')")
    summary = run_pipeline(conn, FakeSheets(), None, None, RunOptions(), NIGHT)
    assert summary.status == "busy" and summary.run_id is None
    conn.execute("update pipeline_runs set started_at = now() - interval '3 hours'")
    assert run_pipeline(conn, FakeSheets(), None, None, RunOptions(), NIGHT).status == "success"
    stale = conn.execute(
        "select status, warnings from pipeline_runs order by started_at"
    ).fetchone()
    assert stale == ("failed", [{"rule": "stale_lock"}])


def test_dry_run_changes_nothing(conn: psycopg.Connection) -> None:
    make_business(conn, "P1-bakery-pune", ["Bun"])
    sheets, mailer = FakeSheets(), FakeMailer()
    sheets.logs["sheet-P1-bakery-pune"] = sheet_rows(["Bun"], 15)
    summary = run_pipeline(conn, sheets, mailer, "a@x.com", RunOptions(dry_run=True), NIGHT)
    assert summary.status == "success" and summary.outcomes[0].lines
    assert count(conn, "daily_logs") == count(conn, "pipeline_runs") == 0
    assert sheets.writes == {} and mailer.sent == []


def test_demo_and_sheetless_businesses_get_no_email(conn: psycopg.Connection) -> None:
    make_business(conn, "DEMO-bakery", ["Bun"], sheet=False, is_demo=True)
    mailer = FakeMailer()
    summary = run_pipeline(conn, FakeSheets(), mailer, "a@x.com", RunOptions(), NIGHT)
    assert summary.outcomes[0].status == "success" and mailer.sent == []


def test_email_failure_makes_run_partial(conn: psycopg.Connection) -> None:
    make_business(conn, "P1-bakery-pune", ["Bun"])
    sheets = FakeSheets()
    sheets.logs["sheet-P1-bakery-pune"] = sheet_rows(["Bun"], 15)
    summary = run_pipeline(conn, sheets, FakeMailer(fail=True), "a@x.com", RunOptions(), NIGHT)
    assert summary.status == "partial" and summary.outcomes[0].status == "success"
    warnings = conn.execute("select warnings from pipeline_runs").fetchone()[0]
    assert {"rule": "email_failed", "detail": "Brevo send failed (HTTP 500)"} in warnings


def test_closed_days_and_missing_days(conn: psycopg.Connection) -> None:
    business = make_business(conn, "P1-bakery-pune", ["Bun"])
    rows = sheet_rows(["Bun"], 15)
    closed_day = TARGET - dt.timedelta(days=2)
    rows = [r for r in rows if r[0] != _serial(closed_day)]
    rows = [r for r in rows if r[0] != _serial(TARGET - dt.timedelta(days=4))]  # missing
    rows.append([_serial(closed_day), "Bun", "", "", "", "", True])
    sheets = FakeSheets()
    sheets.logs["sheet-P1-bakery-pune"] = rows
    (outcome,) = run_pipeline(conn, sheets, None, None, RunOptions(), NIGHT).outcomes
    missing = [i.log_date for i in outcome.issues if i.rule == "missing_day"]
    assert missing == [TARGET - dt.timedelta(days=4)]
    is_open = conn.execute(
        "select is_open from business_days where business_id = %s and day = %s",
        (business, closed_day),
    ).fetchone()
    assert is_open == (False,)


def test_failed_step_is_recorded_when_the_database_rejects(
    conn: psycopg.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_business(conn, "P1-bakery-pune", ["Bun"])
    sheets = FakeSheets()
    sheets.logs["sheet-P1-bakery-pune"] = sheet_rows(["Bun"], 15)

    def boom(*args: object, **kwargs: object) -> None:
        raise psycopg.errors.CheckViolation("value 123 secret-ish detail")

    monkeypatch.setattr(store, "upsert_recommendations", boom)
    (outcome,) = run_pipeline(conn, sheets, None, None, RunOptions(), NIGHT).outcomes
    assert outcome.status == "failed" and outcome.step == "recommend"
    assert outcome.error == "CheckViolation"  # class only: database messages can quote data
    assert count(conn, "daily_logs") == 0  # the business's transaction was rolled back


def test_save_calendar_keeps_started_days(conn: psycopg.Connection) -> None:
    """TC-15.2 through save_calendar: only future days are written."""
    business = make_business(conn, "P1-bakery-pune", ["Bun"], status="pilot")
    today = dt.date.today()
    plan = plan_calendar(today - dt.timedelta(days=3), 2, seed=5)
    assert save_calendar(conn, business, plan, today) == sum(a.date > today for a in plan)
    assert save_calendar(conn, business, plan, today) == sum(a.date > today for a in plan)
    stored = conn.execute(
        "select count(*) from experiment_assignments where business_id = %s", (business,)
    ).fetchone()[0]
    assert stored == sum(a.date > today for a in plan)


def test_three_businesses_by_thirty_items_within_budget(conn: psycopg.Connection) -> None:
    """NFR-1 / TC-14.2: 3 businesses × 30 items in < 2 minutes (fixture, fake Sheet)."""
    sheets = FakeSheets()
    for b in range(3):
        items = [f"Item {b}-{i:02d}" for i in range(30)]
        code = f"P{b + 1}-bakery-pune"
        make_business(conn, code, items)
        sheets.logs[f"sheet-{code}"] = sheet_rows(items, 56, seed=b)
    started = time.perf_counter()
    summary = run_pipeline(conn, sheets, None, None, RunOptions(), NIGHT)
    elapsed = time.perf_counter() - started
    assert summary.status == "success" and len(summary.outcomes) == 3
    assert count(conn, "recommendations") == 90
    assert elapsed < 120, f"nightly fixture took {elapsed:.0f}s"
