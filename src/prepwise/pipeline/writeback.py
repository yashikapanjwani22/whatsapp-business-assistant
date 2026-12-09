"""Tomorrow's rows in the owner's Sheet (FR-10, FR-11, US-6).

* Treatment day: Recommended and Made are both set to Prepwise's number (Made is the
  owner's to change).
* Control day: both stay blank and the banner says "prep as usual". The number is kept in
  the database only (blinding).
* Rows already there for the target date are updated unless the owner has logged Left;
  missing items get new rows after the last used row. Re-running gives the same Sheet.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from prepwise.pipeline.sheet_log import BadCell, cell, parse_date
from prepwise.sheets import COL, FIRST_DATA_ROW, LOG_TAB


@dataclass(frozen=True)
class RecLine:
    item: str
    qty: int
    reason: str
    made: int | None = None  # the owner's override (US-11), pre-filled in Made instead


def banner(code: str, target: dt.date, arm: str | None) -> str:
    day = f"{target:%a %d %b}"
    if arm == "treatment":
        return f"Prepwise · {code} · {day}: use Prepwise numbers / Prepwise की संख्या बनाएँ"
    if arm == "control":
        return f"Prepwise · {code} · {day}: prep as usual / हमेशा की तरह बनाएँ"
    return f"⚠ Prepwise · {code}: not updated for {day}. Prep as usual / सूची अपडेट नहीं हुई"


def banner_update(text: str) -> dict[str, Any]:
    return {"range": f"'{LOG_TAB}'!A1", "values": [[text]]}


def writeback_updates(
    rows: Sequence[Sequence[Any]],
    code: str,
    target: dt.date,
    arm: str,
    lines: Sequence[RecLine],
) -> list[dict[str, Any]]:
    """Value updates (Sheets values:batchUpdate ``data``) for the target date's rows."""
    shown = arm == "treatment"
    existing: dict[str, tuple[int, bool]] = {}  # item → (sheet row, logged?)
    last_used = FIRST_DATA_ROW - 1
    for offset, row in enumerate(rows):
        name = cell(row, COL["item"])
        if name is None:
            continue
        number = FIRST_DATA_ROW + offset
        last_used = number
        try:
            day = parse_date(cell(row, COL["date"]))
        except BadCell:
            continue
        if day == target:
            logged = cell(row, COL["left"]) is not None
            existing.setdefault(str(name).lower(), (number, logged))

    data: list[dict[str, Any]] = [banner_update(banner(code, target, arm))]
    new_rows: list[list[Any]] = []
    for line in lines:
        value: int | str = line.qty if shown else ""
        made: int | str = line.made if shown and line.made is not None else value
        found = existing.get(line.item.lower())
        if found is None:
            new_rows.append([target.isoformat(), line.item, value, made, "", "", False])
        elif not found[1]:
            data.append(
                {"range": f"'{LOG_TAB}'!C{found[0]}:D{found[0]}", "values": [[value, made]]}
            )
    if new_rows:
        first = last_used + 1
        last = first + len(new_rows) - 1
        data.append({"range": f"'{LOG_TAB}'!A{first}:G{last}", "values": new_rows})
    return data


def override_update(
    rows: Sequence[Sequence[Any]], target: dt.date, item: str, qty: int
) -> list[dict[str, Any]]:
    """Set Made for one item on the target date (TC-11.1), unless it is already logged.

    Returns no updates when the row isn't there yet: the nightly run writes it with the
    override already applied.
    """
    for offset, row in enumerate(rows):
        name = cell(row, COL["item"])
        if name is None or str(name).lower() != item.lower():
            continue
        try:
            day = parse_date(cell(row, COL["date"]))
        except BadCell:
            continue
        if day == target and cell(row, COL["left"]) is None:
            number = FIRST_DATA_ROW + offset
            return [{"range": f"'{LOG_TAB}'!D{number}", "values": [[qty]]}]
    return []
