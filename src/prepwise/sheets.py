"""Owner Google Sheet: template layout (FR-3) and a small Sheets REST client.

The Sheet is created by the product owner in their own Drive and shared with the service
account (service accounts have no Drive storage of their own) and with the owner. This
module then formats it. Re-running gives the same result: old Prepwise rules and
protections are removed before new ones are added.

Layout of the "Daily log" tab:
  row 1  banner (the pipeline writes the day's arm here from Stage 6)
  row 2  headers (English / Hindi)
  row 3+ one row per item per day
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from pydantic import SecretStr

API = "https://sheets.googleapis.com/v4/spreadsheets"
SCOPES = ("https://www.googleapis.com/auth/spreadsheets",)

LOG_TAB, ITEMS_TAB, HELP_TAB = "Daily log", "Items", "How to"
ITEMS_TAB_ID, HELP_TAB_ID = 101, 102
FIRST_DATA_ROW = 3  # 1-based
PROTECTION_TAG = "prepwise:"

COLUMNS = (  # (header, width px)
    ("Date / तारीख", 100),
    ("Item / आइटम", 170),
    ("Recommended / सुझाव 🔒", 130),
    ("Made / बनाया", 100),
    ("Left / बचा", 90),
    ("Sold out at / ख़त्म (HH:MM)", 150),
    ("Shop closed / दुकान बंद", 120),
)
COL = {
    name: i for i, name in enumerate(("date", "item", "rec", "made", "left", "soldout", "closed"))
}

HELP_LINES = (
    "How to fill the Daily log (2 minutes at closing) / रोज़ दुकान बंद करते समय भरें",
    "1. Made / बनाया: how many you made today (pre-filled; change if different).",
    "2. Left / बचा: how many were left at closing. 0 or more, and not more than Made.",
    "3. Sold out at / ख़त्म: the time an item ran out (e.g. 14:10). Leave blank if it didn't.",
    "4. Shop closed / दुकान बंद: tick it on days the shop was closed.",
    "Grey columns are filled by Prepwise. Please don't change them.",
    "Prepwise reads this sheet every night and writes tomorrow's rows.",
)

GREY = {"red": 0.94, "green": 0.94, "blue": 0.94}
HEADER_BG = {"red": 0.89, "green": 0.95, "blue": 0.91}
ERROR_BG = {"red": 0.98, "green": 0.85, "blue": 0.83}


@dataclass(frozen=True)
class SheetBusiness:
    code: str
    open_time: dt.time
    close_time: dt.time


def _grid(sheet_id: int, col: int | None = None, end_col: int | None = None, row: int = 2) -> dict:
    rng: dict[str, int] = {"sheetId": sheet_id, "startRowIndex": row}
    if col is not None:
        rng["startColumnIndex"] = col
        rng["endColumnIndex"] = end_col if end_col is not None else col + 1
    return rng


def _tabs(meta: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["properties"]["title"]: s for s in meta.get("sheets", [])}


def tab_requests(meta: dict[str, Any]) -> list[dict[str, Any]]:
    """Make sure the three tabs exist. The first tab is renamed to 'Daily log' if needed."""
    tabs = _tabs(meta)
    requests: list[dict[str, Any]] = []
    if LOG_TAB not in tabs:
        first = meta["sheets"][0]["properties"]
        requests.append(
            {
                "updateSheetProperties": {
                    "properties": {"sheetId": first["sheetId"], "title": LOG_TAB},
                    "fields": "title",
                }
            }
        )
    for title, sheet_id in ((ITEMS_TAB, ITEMS_TAB_ID), (HELP_TAB, HELP_TAB_ID)):
        if title not in tabs:
            requests.append({"addSheet": {"properties": {"sheetId": sheet_id, "title": title}}})
    return requests


def _time_formula(t: dt.time) -> str:
    return f"TIME({t.hour},{t.minute},0)"


def format_requests(meta: dict[str, Any], business: SheetBusiness) -> list[dict[str, Any]]:
    """Formatting, validation and protection for the Daily log tab (tabs must already exist)."""
    tab = _tabs(meta)[LOG_TAB]
    sid = tab["properties"]["sheetId"]
    first = f"{FIRST_DATA_ROW}"
    left, made, sold = f"E{first}", f"D{first}", f"F{first}"
    requests: list[dict[str, Any]] = []

    # Remove earlier Prepwise rules so re-running doesn't stack duplicates.
    for _ in tab.get("conditionalFormats", []):
        requests.append({"deleteConditionalFormatRule": {"sheetId": sid, "index": 0}})
    for p in tab.get("protectedRanges", []):
        if str(p.get("description", "")).startswith(PROTECTION_TAG):
            requests.append({"deleteProtectedRange": {"protectedRangeId": p["protectedRangeId"]}})

    requests += [
        {
            "updateSheetProperties": {
                "properties": {"sheetId": sid, "gridProperties": {"frozenRowCount": 2}},
                "fields": "gridProperties.frozenRowCount",
            }
        },
        {"unmergeCells": {"range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": 1}}},
        {
            "mergeCells": {
                "range": {
                    "sheetId": sid,
                    "startRowIndex": 0,
                    "endRowIndex": 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": len(COLUMNS),
                },
                "mergeType": "MERGE_ALL",
            }
        },
        {
            "repeatCell": {
                "range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": 2},
                "cell": {
                    "userEnteredFormat": {
                        "textFormat": {"bold": True},
                        "backgroundColor": HEADER_BG,
                        "wrapStrategy": "WRAP",
                    }
                },
                "fields": "userEnteredFormat(textFormat,backgroundColor,wrapStrategy)",
            }
        },
        # Prepwise-owned columns are grey.
        {
            "repeatCell": {
                "range": _grid(sid, COL["date"], COL["rec"] + 1),
                "cell": {"userEnteredFormat": {"backgroundColor": GREY}},
                "fields": "userEnteredFormat.backgroundColor",
            }
        },
        _number_format(sid, COL["date"], "DATE", "dd-mmm-yy"),
        _number_format(sid, COL["rec"], "NUMBER", "0"),
        _number_format(sid, COL["made"], "NUMBER", "0"),
        _number_format(sid, COL["left"], "NUMBER", "0"),
        _number_format(sid, COL["soldout"], "TIME", "hh:mm"),
        _validation(
            sid,
            COL["made"],
            {"type": "NUMBER_GREATER_THAN_EQ", "values": [{"userEnteredValue": "0"}]},
            "Made: a whole number, 0 or more / 0 या ज़्यादा",
        ),
        _validation(
            sid,
            COL["left"],
            _custom(f"=AND(ISNUMBER({left}),{left}>=0,{left}<={made},{left}=INT({left}))"),
            "Left: 0 or more, and not more than Made / बनाए से ज़्यादा नहीं",
        ),
        _validation(
            sid,
            COL["soldout"],
            _custom(
                f'=OR({sold}="",AND({sold}>={_time_formula(business.open_time)},'
                f"{sold}<={_time_formula(business.close_time)}))"
            ),
            f"Time between {business.open_time:%H:%M} and {business.close_time:%H:%M}, e.g. 14:10",
        ),
        _validation(sid, COL["closed"], {"type": "BOOLEAN"}, "Tick if the shop was closed"),
        _validation(
            sid,
            COL["item"],
            {
                "type": "ONE_OF_RANGE",
                "values": [{"userEnteredValue": f"='{ITEMS_TAB}'!A2:A"}],
            },
            "Pick an item from the Items tab",
        ),
        {
            "addConditionalFormatRule": {
                "index": 0,
                "rule": {
                    "ranges": [_grid(sid, COL["left"])],
                    "booleanRule": {
                        "condition": _custom(f"=AND(ISNUMBER({left}),{left}>{made})"),
                        "format": {"backgroundColor": ERROR_BG},
                    },
                },
            }
        },
        {
            "addProtectedRange": {
                "protectedRange": {
                    "range": {
                        "sheetId": sid,
                        "startRowIndex": 0,
                        "startColumnIndex": COL["date"],
                        "endColumnIndex": COL["rec"] + 1,
                    },
                    "description": f"{PROTECTION_TAG} filled by Prepwise",
                    "warningOnly": True,
                }
            }
        },
        {
            "addProtectedRange": {
                "protectedRange": {
                    "range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": 2},
                    "description": f"{PROTECTION_TAG} headers",
                    "warningOnly": True,
                }
            }
        },
    ]
    for i, (_, width) in enumerate(COLUMNS):
        requests.append(
            {
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": sid,
                        "dimension": "COLUMNS",
                        "startIndex": i,
                        "endIndex": i + 1,
                    },
                    "properties": {"pixelSize": width},
                    "fields": "pixelSize",
                }
            }
        )
    return requests


def _custom(formula: str) -> dict[str, Any]:
    return {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": formula}]}


def _validation(sid: int, col: int, condition: dict[str, Any], message: str) -> dict[str, Any]:
    return {
        "setDataValidation": {
            "range": _grid(sid, col),
            "rule": {
                "condition": condition,
                "inputMessage": message,
                "strict": True,
                "showCustomUi": True,
            },
        }
    }


def _number_format(sid: int, col: int, kind: str, pattern: str) -> dict[str, Any]:
    return {
        "repeatCell": {
            "range": _grid(sid, col),
            "cell": {"userEnteredFormat": {"numberFormat": {"type": kind, "pattern": pattern}}},
            "fields": "userEnteredFormat.numberFormat",
        }
    }


def value_updates(
    business: SheetBusiness,
    items: list[tuple[str, int]],
    first_day: dt.date | None,
) -> list[dict[str, Any]]:
    """Cell values: banner, headers, Items tab, How-to tab and (optionally) the first day's rows.

    ``items`` is (name, batch_size). Recommended and Made stay blank on the first day
    (baseline: Prepwise has nothing to suggest yet).
    """
    banner = f"Prepwise · {business.code} · fill at closing / दुकान बंद करते समय भरें"
    data: list[dict[str, Any]] = [
        {"range": f"'{LOG_TAB}'!A1", "values": [[banner]]},
        {"range": f"'{LOG_TAB}'!A2", "values": [[h for h, _ in COLUMNS]]},
        {
            "range": f"'{ITEMS_TAB}'!A1",
            "values": [["Item / आइटम", "Tray size / ट्रे"]] + [[n, b] for n, b in items],
        },
        {"range": f"'{HELP_TAB}'!A1", "values": [[line] for line in HELP_LINES]},
    ]
    if first_day is not None:
        day = first_day.isoformat()
        data.append(
            {
                "range": f"'{LOG_TAB}'!A{FIRST_DATA_ROW}",
                "values": [[day, name, "", "", "", "", False] for name, _ in items],
            }
        )
    return data


class SheetsClient:
    """Minimal Sheets v4 client over google-auth's AuthorizedSession (no extra SDK)."""

    def __init__(self, service_account_json: SecretStr, timeout_s: float = 20.0) -> None:
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.service_account import Credentials

        from prepwise.connectivity import service_account_info

        creds = Credentials.from_service_account_info(
            service_account_info(service_account_json), scopes=list(SCOPES)
        )
        self._session = AuthorizedSession(creds)
        self._timeout = timeout_s

    def _call(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        response = self._session.request(method, url, timeout=self._timeout, **kwargs)
        if response.status_code >= 400:
            # Google's error body names the problem (e.g. "caller does not have permission").
            status = response.json().get("error", {}).get("status", "") if response.content else ""
            raise SheetsError(f"Sheets API {response.status_code} {status}".strip())
        return response.json() if response.content else {}

    def metadata(self, spreadsheet_id: str) -> dict[str, Any]:
        fields = "properties.title,sheets(properties,conditionalFormats,protectedRanges)"
        return self._call("GET", f"{API}/{spreadsheet_id}", params={"fields": fields})

    def batch_update(self, spreadsheet_id: str, requests: list[dict[str, Any]]) -> None:
        if requests:
            self._call("POST", f"{API}/{spreadsheet_id}:batchUpdate", json={"requests": requests})

    def write_values(self, spreadsheet_id: str, data: list[dict[str, Any]]) -> None:
        self._call(
            "POST",
            f"{API}/{spreadsheet_id}/values:batchUpdate",
            json={"valueInputOption": "USER_ENTERED", "data": data},
        )

    def clear(self, spreadsheet_id: str, a1_range: str) -> None:
        self._call("POST", f"{API}/{spreadsheet_id}/values/{a1_range}:clear")

    def read_log(self, spreadsheet_id: str) -> list[list[Any]]:
        """Daily-log rows from row 3, unformatted (dates as serials, times as day fractions)."""
        rng = f"'{LOG_TAB}'!A{FIRST_DATA_ROW}:G"
        params = {"valueRenderOption": "UNFORMATTED_VALUE", "dateTimeRenderOption": "SERIAL_NUMBER"}
        result = self._call("GET", f"{API}/{spreadsheet_id}/values/{rng}", params=params)
        return list(result.get("values", []))

    def is_log_empty(self, spreadsheet_id: str) -> bool:
        rng = f"'{LOG_TAB}'!A{FIRST_DATA_ROW}:B{FIRST_DATA_ROW}"
        result = self._call("GET", f"{API}/{spreadsheet_id}/values/{rng}")
        return not result.get("values")


class SheetsError(RuntimeError):
    """A Sheets API call failed. The message holds the HTTP status only."""


def setup_sheet(
    client: SheetsClient,
    spreadsheet_id: str,
    business: SheetBusiness,
    items: list[tuple[str, int]],
    first_day: dt.date,
) -> bool:
    """Format the Sheet; returns True if the first day's rows were written (empty log only)."""
    client.batch_update(spreadsheet_id, tab_requests(client.metadata(spreadsheet_id)))
    meta = client.metadata(spreadsheet_id)
    client.batch_update(spreadsheet_id, format_requests(meta, business))
    write_rows = client.is_log_empty(spreadsheet_id)
    client.clear(spreadsheet_id, f"'{ITEMS_TAB}'!A2:B")  # drop items removed since last run
    client.write_values(
        spreadsheet_id, value_updates(business, items, first_day if write_rows else None)
    )
    return write_rows
