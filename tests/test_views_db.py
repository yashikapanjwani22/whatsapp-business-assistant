"""Owner and admin views, overrides and the demo business against real Postgres (RLS on).

All businesses, items, logs and ratings here are generated test input.
"""

from __future__ import annotations

import datetime as dt
import uuid

import psycopg
import pytest
from pydantic import ValidationError

from prepwise import demo
from prepwise.onboarding import BusinessIn, ItemIn, create_business, upsert_items
from prepwise.pipeline.run import RunOptions, run_pipeline
from prepwise.views import admin, owner
from test_pipeline_db import NIGHT, TARGET, FakeSheets, sheet_rows

pytestmark = pytest.mark.db

ITEMS = ["Bun", "Roll"]


def onboard(
    conn: psycopg.Connection, code: str, status: str = "baseline", is_demo: bool = False
) -> tuple[uuid.UUID, str]:
    business, token = create_business(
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
        [ItemIn(name=n, unit_price=40, unit_cost=14, salvage_value=0, batch_size=1) for n in ITEMS],
    )
    conn.execute(
        "update businesses set status = %s, sheet_id = %s where id = %s",
        (status, f"sheet-{code}", business),
    )
    return business, token


def assign(conn: psycopg.Connection, business: uuid.UUID, day: dt.date, arm: str) -> None:
    conn.execute(
        "insert into experiment_assignments (business_id, date, arm, block_id) "
        "values (%s, %s, %s, 1)",
        (business, day, arm),
    )


def row(conn: psycopg.Connection, business: uuid.UUID) -> admin.BusinessRow:
    (match,) = [b for b in admin.businesses(conn) if b.id == business]
    return match


def item_id(conn: psycopg.Connection, business: uuid.UUID, name: str) -> uuid.UUID:
    return conn.execute(
        "select id from items where business_id = %s and name = %s", (business, name)
    ).fetchone()[0]


def ingest(conn: psycopg.Connection, code: str, days: int, sheets: FakeSheets | None = None):
    sheets = sheets or FakeSheets()
    sheets.logs[f"sheet-{code}"] = sheet_rows(ITEMS, days)
    return run_pipeline(
        conn, sheets, None, None, RunOptions(codes=[code], force=True), NIGHT
    ), sheets


# ── owner view ───────────────────────────────────────────────────────────────────────


def test_token_opens_only_its_business_and_role_is_reset(conn: psycopg.Connection) -> None:
    _, token = onboard(conn, "P1-bakery-pune")
    onboard(conn, "P2-cafe-pune")
    found = owner.resolve(conn, token)
    assert found is not None and found.code == "P1-bakery-pune" and not found.is_demo
    assert owner.resolve(conn, "not-a-token") is None
    assert owner.resolve(conn, "") is None
    assert owner.page(conn, "") is None and owner.page(conn, "nope", NIGHT) is None
    # The owner role ends with the view call: the test connection is back to the admin.
    assert conn.execute("select current_user").fetchone()[0] != "prepwise_owner_view"
    assert conn.execute("select count(*) from businesses").fetchone()[0] == 2


def test_list_states_follow_status_and_arm(conn: psycopg.Connection) -> None:
    business, token = onboard(conn, "P1-bakery-pune")
    ingest(conn, "P1-bakery-pune", 20)
    page = owner.page(conn, token, NIGHT)
    assert page is not None and page.prep.target == TARGET
    assert page.prep.state == "baseline" and page.prep.lines == []

    conn.execute("update businesses set status = 'pilot' where id = %s", (business,))
    assign(conn, business, TARGET, "control")
    ingest(conn, "P1-bakery-pune", 20)  # recommendations exist, but are blinded
    page = owner.page(conn, token, NIGHT)
    assert page is not None and page.prep.state == "prep_as_usual" and page.prep.lines == []

    day = TARGET + dt.timedelta(days=1)
    assign(conn, business, day, "treatment")
    later = owner.prep_list(conn, token, page.business, day)
    assert later.state == "not_updated"  # tomorrow's run hasn't happened


def test_treatment_list_override_and_writeback(conn: psycopg.Connection) -> None:
    """US-11 / TC-11.1: an override shows on the list and pre-fills Made in the Sheet."""
    business, token = onboard(conn, "P1-bakery-pune", status="pilot")
    assign(conn, business, TARGET, "treatment")
    summary, sheets = ingest(conn, "P1-bakery-pune", 20)
    page = owner.page(conn, token, NIGHT)
    assert page is not None and page.prep.state == "use_numbers"
    lines = {line.item: line for line in page.prep.lines}
    recommended = {line.item: line.qty for line in summary.outcomes[0].lines}
    assert {k: v.qty for k, v in lines.items()} == recommended
    assert all(line.make == line.qty and line.reason for line in lines.values())

    bun = lines["Bun"]
    owner.save_override(
        conn, token, TARGET, owner.OverrideIn(item_id=bun.item_id, qty=40, reason="order")
    )
    after = {line.item: line for line in owner.page(conn, token, NIGHT).prep.lines}
    assert after["Bun"].override_qty == 40 and after["Bun"].make == 40
    assert after["Roll"].override_qty is None
    reason = conn.execute("select reason::text from overrides").fetchone()[0]
    assert reason == "order"
    events = conn.execute(
        "select name, props from events where business_id = %s and name = 'override_entered'",
        (business,),
    ).fetchall()
    assert events == [("override_entered", {"target_date": "2026-12-10", "reason": "order"})]

    # Next night's run (same target, forced) writes the override into Made.
    rerun = run_pipeline(
        conn, sheets, None, None, RunOptions(codes=["P1-bakery-pune"], force=True), NIGHT
    )
    made = {line.item: line.made for line in rerun.outcomes[0].lines}
    assert made == {"Bun": 40, "Roll": None}


def test_owner_cannot_override_another_business_item(conn: psycopg.Connection) -> None:
    _, token = onboard(conn, "P1-bakery-pune")
    other, _ = onboard(conn, "P2-cafe-pune")
    foreign = owner.OverrideIn(item_id=item_id(conn, other, "Bun"), qty=5, reason="other")
    with pytest.raises(psycopg.Error):
        owner.save_override(conn, token, TARGET, foreign)


def test_feedback_and_events_are_tied_to_the_token(conn: psycopg.Connection) -> None:
    business, token = onboard(conn, "P1-bakery-pune")
    owner.save_feedback(conn, token, owner.FeedbackIn(rating=4, text="x" * 700))
    owner.record_event(conn, token, "owner_view_opened", {"target_date": "2026-12-10"})
    rating, text = conn.execute(
        "select rating, text from feedback where business_id = %s", (business,)
    ).fetchone()
    assert rating == 4 and len(text) == 500
    names = [
        r[0]
        for r in conn.execute(
            "select name from events where business_id = %s order by name", (business,)
        ).fetchall()
    ]
    assert names == ["feedback_submitted", "owner_view_opened"]
    with pytest.raises(ValueError, match="not an owner event"):
        owner.record_event(conn, token, "log_submitted")


def test_week_money_compares_with_the_baseline(conn: psycopg.Connection) -> None:
    """US-13: week-to-date ₹ vs "usual" = baseline ₹ per day × days logged this week."""
    business, token = onboard(conn, "P1-bakery-pune")
    ingest(conn, "P1-bakery-pune", 5)  # 5 days: too little baseline (TC-13.2)
    early = owner.week_money(conn, token, TARGET)
    assert early.week_start == dt.date(2026, 12, 7) and early.days_logged == 3
    assert not early.baseline_ready and early.baseline_days == 2

    ingest(conn, "P1-bakery-pune", 20)
    week = owner.week_money(conn, token, TARGET)
    assert week.baseline_ready and week.baseline_days == 17 and week.days_logged == 3
    base = conn.execute(
        """select sum(waste_money)::float8, sum(lost_sales_money)::float8
           from item_day_all where business_id = %s and log_date < '2026-12-07'""",
        (business,),
    ).fetchone()
    assert week.usual_waste == pytest.approx(base[0] / 17 * 3)
    assert week.usual_lost == pytest.approx(base[1] / 17 * 3)
    this_week = conn.execute(
        """select sum(waste_money)::float8 from item_day_all
           where business_id = %s and log_date >= '2026-12-07'""",
        (business,),
    ).fetchone()[0]
    assert week.waste == pytest.approx(this_week)


def test_demo_day_only_moves_the_demo(conn: psycopg.Connection) -> None:
    _, token = onboard(conn, "P1-bakery-pune", status="pilot")
    earlier = TARGET - dt.timedelta(days=3)
    page = owner.page(conn, token, NIGHT, demo_day=earlier)
    assert page is not None and page.prep.target == TARGET and page.demo_example_day is None

    demo_id, demo_token = onboard(conn, "DEMO-test", status="pilot", is_demo=True)
    assign(conn, demo_id, earlier, "treatment")
    page = owner.page(conn, demo_token, NIGHT, demo_day=earlier)
    assert page is not None and page.prep.target == earlier
    assert page.demo_example_day == earlier
    future = owner.page(conn, demo_token, NIGHT, demo_day=TARGET + dt.timedelta(days=9))
    assert future is not None and future.prep.target == TARGET  # never past the live list


# ── admin view ───────────────────────────────────────────────────────────────────────


def test_admin_metrics_for_a_pilot(conn: psycopg.Connection) -> None:
    business, _ = onboard(conn, "P1-bakery-pune", status="pilot")
    onboard(conn, "DEMO-test", is_demo=True)
    first_experiment_day = TARGET - dt.timedelta(days=4)
    for k in range(4, -1, -1):
        day = TARGET - dt.timedelta(days=k)
        assign(conn, business, day, "treatment" if k % 2 else "control")
    ingest(conn, "P1-bakery-pune", 20)
    b = row(conn, business)
    assert [x.code for x in admin.businesses(conn, demo_only=True)] == ["DEMO-test"]
    assert [x.code for x in admin.businesses(conn)] == ["P1-bakery-pune", "DEMO-test"]

    comp = admin.compliance(conn, b, TARGET)
    assert comp == {"open_days": 20, "complete_days": 20, "compliance_pct": 100.0}
    run = admin.last_run(conn, b)
    assert run is not None and run["status"] == "success" and run["target_date"] == TARGET
    groups = {g["grp"]: g for g in admin.money_by_group(conn, b)}
    assert set(groups) == {"baseline", "control", "treatment"}
    assert groups["baseline"]["item_days"] == 2 * (20 - 4)
    assert admin.calendar(conn, b)[0][0] == first_experiment_day
    items = {i["name"]: i for i in admin.item_table(conn, b)}
    assert items["Bun"]["critical_ratio"] == 0.65 and items["Bun"]["overrides"] == 0
    assert items["Bun"]["money_lost_per_day"] is not None
    # Logged treatment days had no recommendation in this setup (made before the pilot).
    assert admin.follow_rate(conn, b) == {"treatment_item_days": 0, "follow_rate_pct": None}


def test_admin_edits(conn: psycopg.Connection) -> None:
    business, _ = onboard(conn, "P1-bakery-pune")
    b = row(conn, business)
    admin.set_status(conn, b, "pilot")
    assert row(conn, business).status == "pilot"
    with pytest.raises(ValueError, match="unknown status"):
        admin.set_status(conn, b, "paused")

    bun = item_id(conn, business, "Bun")
    admin.update_item(
        conn,
        bun,
        unit_price=50,
        unit_cost=20,
        salvage_value=5,
        batch_size=6,
        min_display_qty=2,
        active=False,
    )
    saved = conn.execute(
        "select unit_price::float8, batch_size, active from items where id = %s", (bun,)
    ).fetchone()
    assert saved == (50.0, 6, False)
    with pytest.raises(ValidationError):
        admin.update_item(
            conn,
            bun,
            unit_price=10,
            unit_cost=20,
            salvage_value=0,
            batch_size=1,
            min_display_qty=0,
            active=True,
        )

    admin.add_checkin(conn, b, TARGET, "  Week 1 call: logging at closing works  ")
    assert admin.checkins(conn, b) == [(TARGET, "Week 1 call: logging at closing works")]
    with pytest.raises(ValueError, match="empty"):
        admin.add_checkin(conn, b, TARGET, "   ")
    assert admin.recent_feedback(conn, b) == []


# ── demo business ────────────────────────────────────────────────────────────────────


def test_demo_tick_backfills_then_adds_new_days(conn: psycopg.Connection) -> None:
    """FR-17: the demo fills itself, follows the plan on treatment days, and stays out of
    every metric (core_item_day)."""
    today = dt.date(2026, 12, 10)
    assert demo.tick(conn, today, history_days=42) > 0
    business = conn.execute(
        "select id from businesses where code = %s and is_demo", (demo.DEMO_CODE,)
    ).fetchone()[0]
    first, last = conn.execute(
        "select min(log_date), max(log_date) from daily_logs where business_id = %s",
        (business,),
    ).fetchone()
    assert first == today - dt.timedelta(days=42) and last == today - dt.timedelta(days=1)
    assert conn.execute("select count(*) from core_item_day").fetchone()[0] == 0
    sources = conn.execute("select distinct source from daily_logs").fetchall()
    assert sources == [("demo",)]
    followed = conn.execute(
        """select count(*), count(*) filter (where made_qty = recommended_qty)
           from item_day_all where business_id = %s and arm = 'treatment'""",
        (business,),
    ).fetchone()
    assert followed[0] > 0 and followed[0] == followed[1]
    # Plan extends past today, in whole fortnights, and only grows.
    plan_end = conn.execute("select max(date) from experiment_assignments").fetchone()[0]
    assert plan_end >= today + dt.timedelta(days=14)

    assert demo.tick(conn, today, history_days=42) == 0  # same day: nothing new
    assert demo.tick(conn, today + dt.timedelta(days=1), history_days=42) == 1
    owner_page = owner.page(conn, demo.DEMO_TOKEN, NIGHT)
    assert owner_page is not None and owner_page.business.is_demo
