"""An owner's data rights (FR-19, US-20, US-21): export everything, or delete everything.

Every business table references ``businesses`` with ``on delete cascade`` (0001, 0005),
so deleting the business row removes its items, logs, estimates, forecasts,
recommendations, overrides, calendar, events, feedback, check-ins and run records in
one statement (TC-21.1). Nightly run totals in ``pipeline_runs`` hold counts only.
"""

from __future__ import annotations

import csv
import uuid
from pathlib import Path

import psycopg

from prepwise.onboarding import business_id

EXPORTS = {
    "daily_logs": """select i.name as item, d.log_date, d.made_qty, d.leftover_qty, d.sold_qty,
                            d.sold_out_at, d.source::text as source, d.is_synthetic
                     from daily_logs d join items i on i.id = d.item_id
                     where d.business_id = %s order by d.log_date, i.name""",
    "recommendations": """select i.name as item, r.target_date, r.arm::text as arm,
                                 r.recommended_qty, r.reason_text, r.critical_ratio
                          from recommendations r join items i on i.id = r.item_id
                          where i.business_id = %s order by r.target_date, i.name""",
    "overrides": """select i.name as item, o.target_date, o.actual_prep_qty,
                           o.reason::text as reason, o.note, o.created_at
                    from overrides o join items i on i.id = o.item_id
                    where i.business_id = %s order by o.created_at""",
    "items": """select name, active, unit_price, unit_cost, salvage_value, batch_size,
                       min_display_qty
                from items where business_id = %s order by name""",
}

# Every table holding a business's rows, directly or through items (for checking deletes).
BUSINESS_TABLES = {
    "businesses": "select count(*) from businesses where id = %s",
    "items": "select count(*) from items where business_id = %s",
    "business_days": "select count(*) from business_days where business_id = %s",
    "daily_logs": "select count(*) from daily_logs where business_id = %s",
    "experiment_assignments": "select count(*) from experiment_assignments where business_id = %s",
    "events": "select count(*) from events where business_id = %s",
    "feedback": "select count(*) from feedback where business_id = %s",
    "checkins": "select count(*) from checkins where business_id = %s",
    "run_businesses": "select count(*) from run_businesses where business_id = %s",
    "demand_estimates": """select count(*) from demand_estimates de
                           join items i on i.id = de.item_id where i.business_id = %s""",
}


def export_business(conn: psycopg.Connection, code: str, out_dir: Path) -> dict[str, int]:
    """Write one CSV per table for ``code`` into ``out_dir``. Returns rows per file."""
    business = business_id(conn, code)
    out_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for name, query in EXPORTS.items():
        with conn.cursor() as cur:
            cur.execute(query, (business,))
            header = [c.name for c in cur.description or []]
            rows = cur.fetchall()
        path = out_dir / f"{code}-{name}.csv"
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
        counts[name] = len(rows)
    return counts


def remaining_rows(conn: psycopg.Connection, business: uuid.UUID) -> dict[str, int]:
    """Rows still held for ``business`` in each table (all zero after a delete)."""
    return {
        table: conn.execute(query, (business,)).fetchone()[0]  # type: ignore[index]
        for table, query in BUSINESS_TABLES.items()
    }


def delete_business(conn: psycopg.Connection, code: str) -> uuid.UUID:
    """Delete the business and, by cascade, every row it owns. Returns its old id."""
    business = business_id(conn, code)
    with conn.transaction():
        conn.execute("delete from businesses where id = %s", (business,))
        left = {t: n for t, n in remaining_rows(conn, business).items() if n}
        if left:  # pragma: no cover - the schema cascades; this guards future migrations
            raise RuntimeError(f"rows left after delete: {left}")
    return business
