"""Read the owner's Daily log and check it (FR-4, FR-5, US-16).

Rows come from the Sheets API as unformatted values: dates as serial numbers, times as
fractions of a day, ticks as booleans. Owners can also type text, so text is accepted too.

Each problem is an ``Issue`` named after its rule:
* failures: the row is rejected and never used for training;
* warnings: the row is kept (sometimes with the doubtful part dropped) and the run notes it.
"""

from __future__ import annotations

import datetime as dt
import math
import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from prepwise.sheets import COL, FIRST_DATA_ROW

SERIAL_EPOCH = dt.date(1899, 12, 30)  # Google Sheets day 0
JUMP_FACTOR = 5.0
JUMP_MIN_AVERAGE = 2.0  # don't flag jumps on items that usually sell 0-1
MISSING_DAY_LOOKBACK = 7

Severity = Literal["warning", "failure"]
_TIME_RE = re.compile(r"^\s*(\d{1,2})\s*[:.]\s*(\d{2})\s*$")
_DATE_FORMATS = ("%Y-%m-%d", "%d-%b-%y", "%d-%b-%Y", "%d/%m/%Y", "%d/%m/%y")


@dataclass(frozen=True)
class Issue:
    rule: str
    severity: Severity
    detail: str
    row: int | None = None
    item: str | None = None
    log_date: dt.date | None = None

    def as_json(self) -> dict[str, Any]:
        data = asdict(self)
        data["log_date"] = self.log_date.isoformat() if self.log_date else None
        return {k: v for k, v in data.items() if v is not None}


@dataclass(frozen=True)
class CleanLog:
    item_id: uuid.UUID
    item: str
    log_date: dt.date
    made: int
    left: int
    sold_out_at: dt.time | None

    @property
    def sold(self) -> int:
        return self.made - self.left


@dataclass
class ParsedLog:
    logs: list[CleanLog] = field(default_factory=list)
    open_days: set[dt.date] = field(default_factory=set)
    closed_days: set[dt.date] = field(default_factory=set)
    issues: list[Issue] = field(default_factory=list)

    @property
    def rejected(self) -> int:
        return sum(1 for i in self.issues if i.severity == "failure" and i.row is not None)


class BadCell(ValueError):
    """A cell could not be read as the type its column needs."""


def cell(row: Sequence[Any], col: int) -> Any:
    value = row[col] if col < len(row) else None
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def parse_date(value: Any) -> dt.date | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise BadCell("not a date")
    if isinstance(value, int | float):
        return SERIAL_EPOCH + dt.timedelta(days=math.floor(value))
    for fmt in _DATE_FORMATS:
        try:
            return dt.datetime.strptime(str(value), fmt).date()
        except ValueError:
            continue
    raise BadCell("not a date")


def parse_count(value: Any) -> int | None:
    """A whole number (may be negative: the negative-value rule reports that, not this)."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise BadCell("not a whole number")
    if isinstance(value, int | float):
        if not float(value).is_integer():
            raise BadCell("not a whole number")
        return int(value)
    try:
        number = float(str(value).replace(",", ""))
    except ValueError:
        raise BadCell("not a whole number") from None
    if not number.is_integer():
        raise BadCell("not a whole number")
    return int(number)


def parse_time(value: Any) -> dt.time | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise BadCell("not a time")
    if isinstance(value, int | float):
        minutes = round((float(value) % 1) * 24 * 60)
        if minutes >= 24 * 60:
            minutes = 0
        return dt.time(minutes // 60, minutes % 60)
    match = _TIME_RE.match(str(value))
    if match is None:
        raise BadCell("not a time (use HH:MM)")
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        raise BadCell("not a time (use HH:MM)")
    return dt.time(hour, minute)


def parse_tick(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().upper() in {"TRUE", "YES", "Y", "1", "✓"} if value else False


def parse_log(
    rows: Sequence[Sequence[Any]],
    items: Mapping[str, uuid.UUID],
    cutoff: dt.date,
    open_time: dt.time,
    close_time: dt.time,
) -> ParsedLog:
    """Turn Daily-log rows (from row 3) into clean logs, open/closed days and issues.

    ``items`` maps lower-cased item names to ids. Rows dated after ``cutoff`` are
    Prepwise's own rows for days that haven't happened, so they are ignored.
    """
    out = ParsedLog()
    seen: set[tuple[uuid.UUID, dt.date]] = set()
    for offset, row in enumerate(rows):
        number = FIRST_DATA_ROW + offset
        name = cell(row, COL["item"])
        if name is None:
            continue  # blank row (the closed-tick column may still hold an unticked box)
        name = str(name)
        try:
            log_date = parse_date(cell(row, COL["date"]))
        except BadCell as exc:
            out.issues.append(Issue("bad_value", "failure", f"date: {exc}", number, name))
            continue
        if log_date is None:
            out.issues.append(Issue("bad_value", "failure", "date: missing", number, name))
            continue
        if log_date > cutoff:
            continue
        if parse_tick(cell(row, COL["closed"])):
            out.closed_days.add(log_date)
            continue
        issue = _row_issue(out, row, number, name, log_date, items, seen, open_time, close_time)
        if issue is not None:
            out.issues.append(issue)
    out.open_days -= out.closed_days
    return out


def _row_issue(
    out: ParsedLog,
    row: Sequence[Any],
    number: int,
    name: str,
    log_date: dt.date,
    items: Mapping[str, uuid.UUID],
    seen: set[tuple[uuid.UUID, dt.date]],
    open_time: dt.time,
    close_time: dt.time,
) -> Issue | None:
    """Check one dated, not-closed row; append a clean log if it passes."""
    try:
        made = parse_count(cell(row, COL["made"]))
        left = parse_count(cell(row, COL["left"]))
        sold_out = parse_time(cell(row, COL["soldout"]))
    except BadCell as exc:
        return Issue("bad_value", "failure", str(exc), number, name, log_date)
    if left is None:
        return None  # not logged yet: Made may be pre-filled from the recommendation
    if made is None:
        return Issue(
            "made_missing", "failure", "Left is filled but Made is empty", number, name, log_date
        )
    item_id = items.get(name.lower())
    if item_id is None:
        return Issue("unknown_item", "failure", "not in the Items list", number, name, log_date)
    if made < 0 or left < 0:
        return Issue(
            "negative_value", "failure", "Made and Left can't be negative", number, name, log_date
        )
    if left > made:
        return Issue(
            "left_over_more_than_made",
            "failure",
            f"Left {left} > Made {made}",
            number,
            name,
            log_date,
        )
    if (item_id, log_date) in seen:
        return Issue(
            "duplicate_row", "failure", "item logged twice for this date", number, name, log_date
        )
    seen.add((item_id, log_date))
    if sold_out is not None and not open_time <= sold_out <= close_time:
        out.issues.append(
            Issue("sold_out_outside_hours", "warning", "time ignored", number, name, log_date)
        )
        sold_out = None
    if sold_out is not None and left > 0:
        # The database requires "sold out ⇒ nothing left"; trust the count, drop the time.
        out.issues.append(
            Issue("sold_out_with_leftover", "warning", "time ignored", number, name, log_date)
        )
        sold_out = None
    out.logs.append(CleanLog(item_id, name, log_date, made, left, sold_out))
    out.open_days.add(log_date)
    return None


def jump_warnings(
    logs: Sequence[CleanLog], recent_average: Mapping[uuid.UUID, float]
) -> list[Issue]:
    """Flag (but keep) sales 5× above or below the item's recent average (TC-16.2)."""
    issues = []
    for log in logs:
        avg = recent_average.get(log.item_id)
        if avg is None or avg < JUMP_MIN_AVERAGE:
            continue
        if log.sold >= JUMP_FACTOR * avg or log.sold * JUMP_FACTOR <= avg:
            detail = f"sold {log.sold} vs recent average {avg:.1f}"
            issues.append(Issue("sudden_jump", "warning", detail, None, log.item, log.log_date))
    return issues


def missing_day_warnings(
    logged: Mapping[dt.date, int],
    closed_days: set[dt.date],
    active_items: int,
    first_log_date: dt.date | None,
    cutoff: dt.date,
) -> list[Issue]:
    """Open days in the last week with fewer logged items than active items (TC-16.3).

    ``logged`` counts logged items per date (database and this Sheet read combined).
    Nothing is flagged before the business's first logged day.
    """
    if first_log_date is None or active_items == 0:
        return []
    start = max(first_log_date, cutoff - dt.timedelta(days=MISSING_DAY_LOOKBACK - 1))
    issues = []
    day = start
    while day <= cutoff:
        count = logged.get(day, 0)
        if day not in closed_days and count < active_items:
            detail = f"{active_items - count} of {active_items} items not logged"
            issues.append(Issue("missing_day", "warning", detail, log_date=day))
        day += dt.timedelta(days=1)
    return issues
