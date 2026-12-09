"""Weekly report (US-12), export (US-20) and delete (US-21). Generated test input only."""

from __future__ import annotations

import base64
import csv
import datetime as dt
from pathlib import Path
from typing import Any

import psycopg
import pytest
import requests
from pydantic import SecretStr

from prepwise import report
from prepwise.datarights import delete_business, export_business, remaining_rows
from prepwise.pipeline.notify import BrevoMailer
from prepwise.views import owner
from test_pipeline_db import TARGET
from test_views_db import ITEMS, assign, ingest, item_id, onboard

SUNDAY = dt.date(2026, 12, 6)  # last full week before TARGET (Mon 30 Nov – Sun 6 Dec)


def make_report(**kw: Any) -> report.WeeklyReport:
    base = {
        "code": "P1-bakery-pune",
        "week_start": dt.date(2026, 11, 30),
        "week_end": SUNDAY,
        "days_logged": 7,
        "waste": 700.0,
        "lost_sales": 300.0,
        "usual_waste": 1000.0,
        "usual_lost": 500.0,
        "watch": [
            report.WatchItem("Bun", 100.0, 400.0, 3),
            report.WatchItem("Rusk", 300.0, 0.0, 0),
        ],
    }
    return report.WeeklyReport(**(base | kw))


# ── units ────────────────────────────────────────────────────────────────────────────


def test_week_bounds_are_monday_to_sunday() -> None:
    assert report.week_bounds(dt.date(2026, 12, 2)) == (dt.date(2026, 11, 30), SUNDAY)
    assert report.week_bounds(SUNDAY) == (dt.date(2026, 11, 30), SUNDAY)


def test_summary_compares_with_baseline_and_names_items() -> None:
    lines = report.summary_lines(make_report())
    assert lines[1] == "Waste: Rs 700 (usual Rs 1,000)"
    assert lines[3] == "Total lost: Rs 1,000, 33% less than usual."
    assert lines[5] == "  Bun: Rs 500 - sold out on 3 day(s): make a little more"
    assert lines[6] == "  Rusk: Rs 300 - most of the loss is leftovers: make a little less"
    worse = report.summary_lines(make_report(waste=2000.0))
    assert "more than usual" in worse[3]


def test_incomplete_week_and_missing_baseline() -> None:
    """TC-12.2: under 4 days → no ₹ comparison at all."""
    short = make_report(days_logged=3)
    assert not short.complete and short.change_pct is None
    lines = report.summary_lines(short)
    assert len(lines) == 2 and lines[1].startswith("Incomplete week")
    fresh = make_report(usual_waste=None, usual_lost=None)
    assert report.summary_lines(fresh)[3] == "Baseline still being built, so no comparison yet."


def test_pdf_and_email() -> None:
    pdf = report.render_pdf(
        make_report(code="P1-bäckerei", watch=[report.WatchItem("पाव", 1, 2, 1)])
    )
    assert pdf.startswith(b"%PDF") and len(pdf) > 800
    subject, text, html_body = report.email_bodies([make_report(), make_report(code="P2-cafe")])
    assert "Sun 06 Dec" in subject
    assert "P2-cafe" in text and "<h3>P1-bakery-pune</h3>" in html_body
    assert report.pdf_name(make_report()) == "prepwise-P1-bakery-pune-2026-12-06.pdf"
    with pytest.raises(ValueError):
        report.email_bodies([])


def test_brevo_sends_attachments(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: dict[str, Any] = {}

    class Ok:
        status_code = 201

    def fake_post(url: str, **kwargs: Any) -> Ok:
        sent.clear()
        sent.update(kwargs["json"])
        return Ok()

    monkeypatch.setattr(requests, "post", fake_post)
    mailer = BrevoMailer(SecretStr("test-key"), "sender@example.com")
    mailer.send("admin@example.com", "s", "t", "<p>h</p>", [("r.pdf", b"%PDF-1")])
    assert sent["attachment"] == [
        {"name": "r.pdf", "content": base64.b64encode(b"%PDF-1").decode()}
    ]
    mailer.send("admin@example.com", "s", "t", "<p>h</p>")
    assert "attachment" not in sent and mailer.sent == 2


# ── database ─────────────────────────────────────────────────────────────────────────


@pytest.mark.db
def test_report_from_logs_and_demo_never_reported(conn: psycopg.Connection) -> None:
    business, _ = onboard(conn, "P1-bakery-pune", status="pilot")
    onboard(conn, "DEMO-test", status="pilot", is_demo=True)
    assign(conn, business, SUNDAY - dt.timedelta(days=6), "control")  # experiment from Mon 30 Nov
    ingest(conn, "P1-bakery-pune", 20)  # 20 Nov – 9 Dec
    assert [c for _, c in report.reportable(conn)] == ["P1-bakery-pune"]  # TC-12.3

    weekly = report.build_report(conn, business, "P1-bakery-pune", dt.date(2026, 12, 2))
    assert (weekly.week_start, weekly.week_end) == (dt.date(2026, 11, 30), SUNDAY)
    assert weekly.days_logged == 7 and weekly.complete
    base = conn.execute(
        """select count(distinct log_date), sum(waste_money)::float8,
                  sum(lost_sales_money)::float8
           from item_day_all where business_id = %s and log_date < '2026-11-30'""",
        (business,),
    ).fetchone()
    assert base[0] == 10
    assert weekly.usual_waste == pytest.approx(base[1] / 10 * 7)
    assert weekly.usual_lost == pytest.approx(base[2] / 10 * 7)
    assert 1 <= len(weekly.watch) <= 3 and {w.name for w in weekly.watch} <= set(ITEMS)
    totals = [w.total for w in weekly.watch]
    assert totals == sorted(totals, reverse=True)

    partial = report.build_report(conn, business, "P1-bakery-pune", TARGET)  # Mon 7 – 9 Dec
    assert partial.days_logged == 3 and not partial.complete


@pytest.mark.db
def test_export_contains_only_that_business(conn: psycopg.Connection, tmp_path: Path) -> None:
    """TC-20.1 / TC-20.2."""
    onboard(conn, "P1-bakery-pune")
    onboard(conn, "P2-cafe-pune")
    ingest(conn, "P1-bakery-pune", 10)
    ingest(conn, "P2-cafe-pune", 12)
    counts = export_business(conn, "P1-bakery-pune", tmp_path)
    assert counts["daily_logs"] == 10 * len(ITEMS) and counts["items"] == len(ITEMS)
    with (tmp_path / "P1-bakery-pune-daily_logs.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 20 and {r["item"] for r in rows} == set(ITEMS)
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "P1-bakery-pune-daily_logs.csv",
        "P1-bakery-pune-items.csv",
        "P1-bakery-pune-overrides.csv",
        "P1-bakery-pune-recommendations.csv",
    ]
    with pytest.raises(LookupError):
        export_business(conn, "nope", tmp_path)


@pytest.mark.db
def test_delete_removes_every_row_and_spares_others(conn: psycopg.Connection) -> None:
    """TC-21.1: no row for the business remains in any table."""
    business, token = onboard(conn, "P1-bakery-pune", status="pilot")
    other, _ = onboard(conn, "P2-cafe-pune")
    assign(conn, business, TARGET, "treatment")
    ingest(conn, "P1-bakery-pune", 15)
    ingest(conn, "P2-cafe-pune", 15)
    bun = item_id(conn, business, "Bun")
    owner.save_override(conn, token, TARGET, owner.OverrideIn(item_id=bun, qty=9, reason="order"))
    owner.save_feedback(conn, token, owner.FeedbackIn(rating=5))
    assert all(n > 0 for t, n in remaining_rows(conn, business).items() if t != "checkins")

    assert delete_business(conn, "P1-bakery-pune") == business
    assert set(remaining_rows(conn, business).values()) == {0}
    for table in ("recommendations", "forecasts", "overrides"):
        q = f"select count(*) from {table} where item_id = %s"  # noqa: S608 - fixed names
        assert conn.execute(q, (bun,)).fetchone()[0] == 0
    assert remaining_rows(conn, other)["daily_logs"] == 15 * len(ITEMS)
    assert owner.resolve(conn, token) is None
    with pytest.raises(LookupError):
        delete_business(conn, "P1-bakery-pune")
