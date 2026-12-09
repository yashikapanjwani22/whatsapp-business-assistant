"""Weekly ₹ report (FR-15, US-12): waste ₹, lost-sales ₹, change vs baseline, 3 items to watch.

Sent after Sunday's nightly run as one email to the product owner (Prepwise stores no
owner contact details, D4/D5) with a one-page PDF per business, ready to forward on
WhatsApp. The demo business never gets one (TC-12.3). A week with fewer than 4 logged
days is reported as incomplete, without ₹ comparisons (TC-12.2).

Money uses the metrics.md rule (item_day_all, the same ₹ as core_item_day).
"""

from __future__ import annotations

import datetime as dt
import html
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

import psycopg

MIN_DAYS = 4
MIN_BASELINE_DAYS = 7
WATCH_ITEMS = 3


@dataclass(frozen=True)
class WatchItem:
    name: str
    waste: float
    lost_sales: float
    sold_out_days: int

    @property
    def total(self) -> float:
        return self.waste + self.lost_sales

    @property
    def advice(self) -> str:
        if self.lost_sales > self.waste:
            return f"sold out on {self.sold_out_days} day(s): make a little more"
        return "most of the loss is leftovers: make a little less"


@dataclass(frozen=True)
class WeeklyReport:
    code: str
    week_start: dt.date  # Monday
    week_end: dt.date  # Sunday
    days_logged: int
    waste: float
    lost_sales: float
    usual_waste: float | None  # baseline ₹ per logged day × days logged this week
    usual_lost: float | None
    watch: list[WatchItem] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return self.days_logged >= MIN_DAYS

    @property
    def total(self) -> float:
        return self.waste + self.lost_sales

    @property
    def usual_total(self) -> float | None:
        if self.usual_waste is None or self.usual_lost is None:
            return None
        return self.usual_waste + self.usual_lost

    @property
    def change_pct(self) -> float | None:
        usual = self.usual_total
        if not self.complete or usual is None or usual == 0:
            return None
        return 100.0 * (self.total - usual) / usual


def week_bounds(week_end: dt.date) -> tuple[dt.date, dt.date]:
    """The Monday-to-Sunday week that contains ``week_end``."""
    start = week_end - dt.timedelta(days=week_end.weekday())
    return start, start + dt.timedelta(days=6)


def build_report(
    conn: psycopg.Connection, business: uuid.UUID, code: str, week_end: dt.date
) -> WeeklyReport:
    start, end = week_bounds(week_end)
    row = conn.execute(
        """select count(distinct log_date) filter (where log_date between %(s)s and %(e)s),
                  coalesce(sum(waste_money) filter (where log_date between %(s)s and %(e)s),
                           0)::float8,
                  coalesce(sum(lost_sales_money) filter (where log_date between %(s)s and %(e)s),
                           0)::float8,
                  count(distinct log_date) filter (where phase = 'baseline' and log_date < %(s)s),
                  coalesce(sum(waste_money) filter (where phase = 'baseline'
                                                      and log_date < %(s)s), 0)::float8,
                  coalesce(sum(lost_sales_money) filter (where phase = 'baseline'
                                                           and log_date < %(s)s), 0)::float8
           from item_day_all where business_id = %(b)s""",
        {"s": start, "e": end, "b": business},
    ).fetchone()
    if row is None:  # pragma: no cover - an aggregate always returns one row
        raise RuntimeError("aggregate returned no row")
    days, waste, lost, base_days, base_waste, base_lost = row
    usual_waste = usual_lost = None
    if base_days >= MIN_BASELINE_DAYS and days:
        usual_waste = base_waste / base_days * days
        usual_lost = base_lost / base_days * days
    watch = [
        WatchItem(name, w, ls, so)
        for name, w, ls, so in conn.execute(
            """select i.name, sum(c.waste_money)::float8, sum(c.lost_sales_money)::float8,
                      count(*) filter (where c.sold_out)
               from item_day_all c join items i on i.id = c.item_id
               where c.business_id = %s and c.log_date between %s and %s
               group by i.name
               having sum(c.waste_money + c.lost_sales_money) > 0
               order by sum(c.waste_money + c.lost_sales_money) desc, i.name
               limit %s""",
            (business, start, end, WATCH_ITEMS),
        ).fetchall()
    ]
    return WeeklyReport(code, start, end, days, waste, lost, usual_waste, usual_lost, watch)


def reportable(conn: psycopg.Connection, codes: Sequence[str] | None = None) -> list[tuple]:
    """(id, code) of businesses that get reports: baseline or pilot, never demo or SYNTHETIC."""
    query = """select id, code from businesses
               where status in ('baseline', 'pilot') and not is_demo and not is_synthetic"""
    params: tuple = ()
    if codes:
        query += " and code = any(%s)"
        params = (list(codes),)
    return conn.execute(query + " order by code", params).fetchall()


# ── rendering ────────────────────────────────────────────────────────────────────────


def _rs(value: float | None) -> str:
    return "-" if value is None else f"Rs {value:,.0f}"


def _period(report: WeeklyReport) -> str:
    return f"{report.week_start:%a %d %b} to {report.week_end:%a %d %b %Y}"


def summary_lines(report: WeeklyReport) -> list[str]:
    """Plain lines shared by the PDF, the email and the WhatsApp text."""
    lines = [f"Week {_period(report)}: {report.days_logged} day(s) logged."]
    if not report.complete:
        lines.append(
            f"Incomplete week: fewer than {MIN_DAYS} days logged, so no comparison this week."
        )
        return lines
    lines.append(f"Waste: {_rs(report.waste)} (usual {_rs(report.usual_waste)})")
    lines.append(f"Lost sales: {_rs(report.lost_sales)} (usual {_rs(report.usual_lost)})")
    change = report.change_pct
    if change is None:
        lines.append("Baseline still being built, so no comparison yet.")
    else:
        word = "less" if change < 0 else "more"
        lines.append(f"Total lost: {_rs(report.total)}, {abs(change):.0f}% {word} than usual.")
    if report.watch:
        lines.append("Items to watch:")
        lines += [f"  {w.name}: {_rs(w.total)} - {w.advice}" for w in report.watch]
    return lines


def _latin1(text: str) -> str:
    """The PDF's core font is Latin-1 only; anything else becomes '?'."""
    return text.encode("latin-1", "replace").decode("latin-1")


def render_pdf(report: WeeklyReport) -> bytes:
    from fpdf import FPDF

    pdf = FPDF(format=(148, 210))  # A5 in mm
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(
        0, 9, _latin1(f"Prepwise weekly report - {report.code}"), new_x="LMARGIN", new_y="NEXT"
    )
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, _latin1(_period(report)), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    for line in summary_lines(report)[1:]:
        bold = line == "Items to watch:" or line.startswith("Total lost")
        pdf.set_font("Helvetica", "B" if bold else "", 11)
        pdf.multi_cell(0, 6, _latin1(line), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(
        0,
        4,
        "Waste = leftovers x (cost - salvage). Lost sales = estimated unmet demand x "
        "(price - cost). 'Usual' = your baseline weeks' average per logged day.",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    return bytes(pdf.output())


def email_bodies(reports: Sequence[WeeklyReport]) -> tuple[str, str, str]:
    """(subject, text, html) of the one weekly email to the product owner."""
    if not reports:
        raise ValueError("no reports")
    week_end = reports[0].week_end
    subject = f"Prepwise weekly reports · week ending {week_end:%a %d %b}"
    text_parts, html_parts = [], []
    for report in reports:
        lines = summary_lines(report)
        text_parts.append(f"{report.code}\n" + "\n".join(lines))
        items = "".join(f"<li>{html.escape(line.strip())}</li>" for line in lines)
        html_parts.append(f"<h3>{html.escape(report.code)}</h3><ul>{items}</ul>")
    footer = "One PDF per business is attached, ready to forward to its owner."
    text = "\n\n".join(text_parts) + f"\n\n{footer}"
    return subject, text, "".join(html_parts) + f"<p>{footer}</p>"


def pdf_name(report: WeeklyReport) -> str:
    return f"prepwise-{report.code}-{report.week_end.isoformat()}.pdf"
