"""One nightly run (F3, FR-4 to FR-11, FR-20).

For each business in baseline or pilot, in its own database transaction:
  read_sheet → ingest (checks, upsert, events) → demand → forecast → recommend
then, after commit, write_back to the Sheet. One business failing is recorded and the
others carry on (TC-14.3); its Sheet banner says "not updated" so the owner preps as usual
(TC-9.2). At the end: one digest email with every list and WhatsApp link (TC-9.1), and an
alert naming each failed business and step (TC-17.1).

Target date: the business's local date + 1 when the run starts after noon (the 22:30
run), else the local date itself (the 05:00 catch-up run). The catch-up skips businesses
already done for that date.
"""

from __future__ import annotations

import datetime as dt
import logging
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import psycopg

from prepwise.demand import DEFAULT_MAX_SCALE, estimate_demand, linear_profile
from prepwise.pipeline import store
from prepwise.pipeline.forecast import NEW_ITEM_MODEL, ItemForecast, build_panel, forecast_business
from prepwise.pipeline.notify import BusinessList, Mailer, NotifyError, digest, failure_alert
from prepwise.pipeline.recommend import ItemFacts, quantity, reason
from prepwise.pipeline.sheet_log import (
    CleanLog,
    Issue,
    jump_warnings,
    missing_day_warnings,
    parse_log,
)
from prepwise.pipeline.writeback import RecLine, banner, banner_update, writeback_updates
from prepwise.sheets import SheetsError

log = logging.getLogger(__name__)

CATCH_UP_BEFORE_HOUR = 12
JUMP_WINDOW_DAYS = 14
SAFE_ERRORS = (SheetsError, NotifyError, LookupError, ValueError)  # messages hold no data

Status = Literal["success", "failed", "skipped"]


class SheetPort(Protocol):
    def read_log(self, spreadsheet_id: str) -> list[list[Any]]: ...
    def write_values(self, spreadsheet_id: str, data: list[dict[str, Any]]) -> None: ...


@dataclass(frozen=True)
class RunOptions:
    codes: Sequence[str] | None = None
    target: dt.date | None = None
    force: bool = False
    dry_run: bool = False
    send_email: bool = True


@dataclass
class Outcome:
    code: str
    status: Status
    step: str
    target: dt.date
    arm: str | None = None
    rows_ingested: int = 0
    rows_rejected: int = 0
    issues: list[Issue] = field(default_factory=list)
    lines: list[RecLine] = field(default_factory=list)
    error: str | None = None
    is_demo: bool = False


@dataclass
class RunSummary:
    run_id: uuid.UUID | None
    status: str  # success / partial / failed / busy
    outcomes: list[Outcome] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=dict)


def target_date_for(now: dt.datetime, timezone: str) -> dt.date:
    local = now.astimezone(ZoneInfo(timezone))
    if local.hour < CATCH_UP_BEFORE_HOUR:
        return local.date()
    return local.date() + dt.timedelta(days=1)


def _safe_error(exc: BaseException) -> str:
    if isinstance(exc, SAFE_ERRORS):
        return f"{type(exc).__name__}: {exc}"[:200]
    return type(exc).__name__  # database and library errors may quote data; keep the class


def run_pipeline(
    conn: psycopg.Connection,
    sheets: SheetPort | None,
    mailer: Mailer | None,
    admin_email: str | None,
    options: RunOptions,
    now: dt.datetime | None = None,
) -> RunSummary:
    """Run once. In dry-run mode every database change is rolled back and nothing is sent."""
    now = now or dt.datetime.now(dt.UTC)
    if options.dry_run:
        with conn.transaction(force_rollback=True):
            return _run(conn, sheets, None, None, options, now)
    return _run(conn, sheets, mailer, admin_email, options, now)


def _run(
    conn: psycopg.Connection,
    sheets: SheetPort | None,
    mailer: Mailer | None,
    admin_email: str | None,
    options: RunOptions,
    now: dt.datetime,
) -> RunSummary:
    run_id = store.start_run(conn)
    if run_id is None:
        return RunSummary(None, "busy")
    stats: Counter[str] = Counter()
    outcomes: list[Outcome] = []
    try:
        for business in store.load_businesses(conn, options.codes):
            target = options.target or target_date_for(now, business.timezone)
            if not options.force and store.already_done(conn, business.id, target):
                outcomes.append(Outcome(business.code, "skipped", "done_earlier", target))
                continue
            outcome = _process(conn, sheets, business, target, run_id, stats, options.dry_run)
            store.record_business(
                conn,
                run_id,
                business.id,
                target,
                outcome.status,
                outcome.step,
                outcome.arm,
                outcome.rows_ingested,
                outcome.rows_rejected,
                outcome.issues,
            )
            stats["businesses_" + outcome.status] += 1
            outcomes.append(outcome)
        email_problem = _notify(mailer, admin_email, run_id, outcomes, stats, options.send_email)
    except Exception:
        store.finish_run(conn, run_id, "failed", options.target, 0, 0, [], dict(stats))
        if mailer and admin_email:
            _send_alert(mailer, admin_email, run_id, [("(all)", "run", "crashed")], stats)
        raise
    done = [o for o in outcomes if o.status != "skipped"]
    failed = [o for o in done if o.status == "failed"]
    if done and len(failed) == len(done):
        status = "failed"
    elif failed or email_problem:
        status = "partial"
    else:
        status = "success"
    summary_warnings = _warning_summary(done)
    if email_problem:
        summary_warnings.append({"rule": "email_failed", "detail": email_problem})
    targets = [o.target for o in done]
    store.finish_run(
        conn,
        run_id,
        status,
        max(targets) if targets else options.target,
        sum(o.rows_ingested for o in done),
        sum(o.rows_rejected for o in done),
        summary_warnings,
        dict(stats),
    )
    return RunSummary(run_id, status, outcomes, dict(stats))


def _warning_summary(outcomes: Sequence[Outcome]) -> list[dict[str, Any]]:
    summary: list[dict[str, Any]] = []
    for o in outcomes:
        counts = Counter(i.rule for i in o.issues)
        summary += [{"code": o.code, "rule": r, "count": n} for r, n in sorted(counts.items())]
        if o.status == "failed":
            summary.append({"code": o.code, "rule": "business_failed", "step": o.step})
    return summary


def _process(
    conn: psycopg.Connection,
    sheets: SheetPort | None,
    business: store.Business,
    target: dt.date,
    run_id: uuid.UUID,
    stats: Counter[str],
    dry_run: bool,
) -> Outcome:
    outcome = Outcome(business.code, "success", "read_sheet", target, is_demo=business.is_demo)
    try:
        rows: list[list[Any]] = []
        if business.sheet_id and sheets is not None:
            rows = sheets.read_log(business.sheet_id)
            stats["sheet_reads"] += 1
        with conn.transaction():
            _build(conn, business, target, rows, run_id, outcome)
        outcome.step = "write_back"
        if business.sheet_id and sheets is not None and not dry_run:
            updates = writeback_updates(
                rows, business.code, target, outcome.arm or "control", outcome.lines
            )
            sheets.write_values(business.sheet_id, updates)
            stats["sheet_writes"] += 1
        outcome.step = "done"
    except Exception as exc:
        outcome.status = "failed"
        outcome.error = _safe_error(exc)
        outcome.lines = []
        log.warning("business %s failed at %s: %s", business.code, outcome.step, outcome.error)
        if business.sheet_id and sheets is not None and not dry_run:
            try:  # best effort: tell the owner the list is stale
                sheets.write_values(
                    business.sheet_id, [banner_update(banner(business.code, target, None))]
                )
                stats["sheet_writes"] += 1
            except Exception:  # noqa: S110 - the failure itself is already recorded
                pass
    return outcome


def _build(
    conn: psycopg.Connection,
    business: store.Business,
    target: dt.date,
    rows: list[list[Any]],
    run_id: uuid.UUID,
    outcome: Outcome,
) -> None:
    """Database part of one business's run: ingest → demand → forecast → recommend."""
    cutoff = target - dt.timedelta(days=1)
    items = store.load_items(conn, business.id)

    outcome.step = "ingest"
    parsed = parse_log(
        rows, {i.name.lower(): i.id for i in items}, cutoff, business.open_time, business.close_time
    )
    changed = store.upsert_logs(conn, business.id, parsed.logs)
    store.upsert_business_days(conn, business.id, parsed.open_days, parsed.closed_days)
    new_dates = Counter(d for _, d, inserted in changed if inserted)
    store.log_submitted_events(conn, business.id, dict(new_dates))
    outcome.rows_ingested = len(changed)
    outcome.rows_rejected = parsed.rejected

    history = store.load_history(conn, business.id, cutoff)
    closed = store.closed_days(conn, business.id)
    active = [i for i in items if i.active]
    changed_keys = {(i, d) for i, d, _ in changed}
    outcome.issues = [
        *parsed.issues,
        *jump_warnings(
            [x for x in parsed.logs if (x.item_id, x.log_date) in changed_keys],
            _recent_averages(history, parsed.logs),
        ),
        *missing_day_warnings(
            _logged_per_day(history, {i.id for i in active}),
            closed,
            len(active),
            history["log_date"].min() if not history.empty else None,
            cutoff,
        ),
    ]

    outcome.step = "demand"
    history["demand"] = _demand(history, business)
    store.upsert_demand(
        conn,
        history[["item_id", "log_date", "demand"]],
        np.where(history["sold_out_at"].isna(), "sold", "linear_profile").tolist(),
        run_id,
    )

    outcome.step = "forecast"
    active_ids = {i.id for i in active}
    panel = build_panel(history[history["item_id"].isin(active_ids)], cutoff, closed)
    forecasts = forecast_business(panel, target, {i.id: i.critical_ratio for i in active})
    for item in active:
        forecasts.setdefault(item.id, ItemForecast(item.id, NEW_ITEM_MODEL, 0, None, None))
    store.upsert_forecasts(
        conn,
        target,
        [
            (f.item_id, f.model, f.point, f.p10, f.p50, f.p90)
            for f in forecasts.values()
            if f.point is not None
        ],
        run_id,
    )

    outcome.step = "recommend"
    arm = store.arm_for(conn, business, target)
    if arm is None:
        outcome.issues.append(
            Issue("no_experiment_arm", "warning", "pilot day not in the plan; shown as control")
        )
        arm = "control"
    outcome.arm = arm
    holiday = store.calendar_note(conn, target)
    recs = []
    for item in active:
        f = forecasts[item.id]
        qty = quantity(f, item.batch_size, item.min_display_qty)
        text = reason(f, _facts(history, item.id, target), target, holiday)
        recs.append((item.id, qty, item.critical_ratio, text))
        outcome.lines.append(RecLine(item.name, qty, text))
    store.upsert_recommendations(conn, target, arm, recs, run_id)


def _demand(history: pd.DataFrame, business: store.Business) -> pd.Series:
    """Censored-demand estimate (FR-6) with the linear profile over opening hours."""
    if history.empty:
        return pd.Series(dtype=float)
    profile = linear_profile(_minute(business.open_time), _minute(business.close_time))
    minutes = [np.nan if pd.isna(t) else _minute(t) for t in history["sold_out_at"]]
    values = estimate_demand(history["sold"].to_numpy(float), minutes, profile, DEFAULT_MAX_SCALE)
    return pd.Series(values, index=history.index)


def _minute(t: dt.time) -> int:
    return t.hour * 60 + t.minute


def _recent_averages(history: pd.DataFrame, logs: Sequence[CleanLog]) -> dict[uuid.UUID, float]:
    """Average sold per item over the 14 days before its earliest changed log."""
    if history.empty or not logs:
        return {}
    out: dict[uuid.UUID, float] = {}
    earliest: dict[uuid.UUID, dt.date] = {}
    for x in logs:
        earliest[x.item_id] = min(earliest.get(x.item_id, x.log_date), x.log_date)
    for item_id, first in earliest.items():
        window = history[
            (history["item_id"] == item_id)
            & (history["log_date"] < first)
            & (history["log_date"] >= first - dt.timedelta(days=JUMP_WINDOW_DAYS))
        ]
        if len(window) >= 3:
            out[item_id] = float(window["sold"].mean())
    return out


def _logged_per_day(history: pd.DataFrame, active: set[uuid.UUID]) -> dict[dt.date, int]:
    if history.empty:
        return {}
    counts = history[history["item_id"].isin(active)].groupby("log_date").size()
    return {k: int(v) for k, v in counts.items()}


def _facts(history: pd.DataFrame, item_id: uuid.UUID, target: dt.date) -> ItemFacts:
    rows = history[history["item_id"] == item_id]
    demand = pd.Series(rows["demand"].to_numpy(float), index=pd.to_datetime(rows["log_date"]))
    week = rows[rows["log_date"] >= target - dt.timedelta(days=7)]
    return ItemFacts(demand, int(week["sold_out_at"].notna().sum()))


def _notify(
    mailer: Mailer | None,
    admin_email: str | None,
    run_id: uuid.UUID,
    outcomes: Sequence[Outcome],
    stats: Counter[str],
    send_email: bool,
) -> str | None:
    """Send the digest and any failure alert. Returns a problem description, or None."""
    if mailer is None or admin_email is None or not send_email:
        return None
    problem = None
    entries = [
        BusinessList(o.code, o.target, o.arm or "control", o.lines)
        for o in outcomes
        if o.status == "success" and not o.is_demo
    ]
    if entries:
        subject, text, body = digest(entries, sum(len(o.issues) for o in outcomes))
        try:
            mailer.send(admin_email, subject, text, body)
            stats["emails_sent"] += 1
        except NotifyError as exc:
            problem = str(exc)
    failures = [(o.code, o.step, o.error or "") for o in outcomes if o.status == "failed"]
    if failures:
        problem = _send_alert(mailer, admin_email, run_id, failures, stats) or problem
    return problem


def _send_alert(
    mailer: Mailer,
    admin_email: str,
    run_id: uuid.UUID,
    failures: Sequence[tuple[str, str, str]],
    stats: Counter[str],
) -> str | None:
    subject, text, body = failure_alert(str(run_id), failures)
    try:
        mailer.send(admin_email, subject, text, body)
        stats["emails_sent"] += 1
    except NotifyError as exc:
        return str(exc)
    return None
