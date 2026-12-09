"""Onboarding, calendar and Sheet template: logic without network or database."""

import datetime as dt
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from prepwise import sheets
from prepwise.calendar_data import build_calendar
from prepwise.onboarding import BusinessIn, ItemIn, new_token, owner_link, parse_items_csv

BUSINESS = sheets.SheetBusiness("P1-bakery-pune", dt.time(8, 0), dt.time(20, 0))
ITEMS = [("Bun maska", 6), ("Pav", 12)]

CATALOGUE = """name,unit_price,unit_cost,salvage_value,batch_size,shelf_life_days,min_display_qty
Pav,20,8,2,12,1,6
Veg puff,25,9,,6,,
Cream roll,30,30,0,1,1,0
Black forest 1kg,600,250,0,1,2,1
Rusk,10,4,5,1,30,0
pav,20,8,2,12,1,6
,15,5,0,1,1,0
Cake slice,abc,10,0,1,1,0
"""


# --- business and items (US-1, US-2) -----------------------------------------------------


def test_business_hours_must_be_ordered() -> None:  # TC-1.2
    with pytest.raises(ValidationError, match="closing time"):
        BusinessIn(
            code="P1-bakery-pune",
            type="bakery",
            city="Pune",
            open_time=dt.time(20),
            close_time=dt.time(8),
        )


@pytest.mark.parametrize("code", ["P1 bakery", "Pünë", "x", "a" * 41])
def test_business_code_is_restricted(code: str) -> None:
    with pytest.raises(ValidationError):
        BusinessIn(code=code, type="cafe", city="Pune", open_time="08:00", close_time="20:00")


def test_item_critical_ratio() -> None:  # TC-2.1
    item = ItemIn(name="Pav", unit_price=20, unit_cost=8, salvage_value=2)
    assert round(item.critical_ratio, 2) == 0.67


def test_items_csv_keeps_valid_rows_and_explains_the_rest(tmp_path: Path) -> None:  # TC-2.2/2.3
    path = tmp_path / "items.csv"
    path.write_text(CATALOGUE, encoding="utf-8")
    items, errors = parse_items_csv(path)
    assert [i.name for i in items] == ["Pav", "Veg puff", "Black forest 1kg"]
    assert items[1].salvage_value == 0 and items[1].shelf_life_days == 1  # blanks -> defaults
    by_line = {e.line: e.message for e in errors}
    assert "unit_cost < unit_price" in by_line[4]  # cost == price
    assert "salvage_value <= unit_cost" in by_line[6]  # salvage > cost
    assert by_line[7] == "duplicate item name"
    assert by_line[8] == "name: Field required"
    assert by_line[9].startswith("unit_price: Input should be a valid number")


def test_items_csv_needs_core_columns(tmp_path: Path) -> None:
    path = tmp_path / "items.csv"
    path.write_text("name,price\nPav,20\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unit_cost, unit_price"):
        parse_items_csv(path)


def test_tokens_are_long_random_and_url_safe() -> None:
    tokens = {new_token() for _ in range(50)}
    assert len(tokens) == 50
    assert all(len(t) == 32 and t.replace("-", "").replace("_", "").isalnum() for t in tokens)


def test_owner_link() -> None:
    assert owner_link("https://app.example/", "abc-_1") == "https://app.example/?b=abc-_1"


# --- calendar ----------------------------------------------------------------------------


def test_calendar_flags_holidays_and_festivals() -> None:
    days = {d.date: d for d in build_calendar(dt.date(2026, 1, 1), dt.date(2026, 12, 31))}
    assert len(days) == 365
    diwali = days[dt.date(2026, 11, 8)]
    assert diwali.is_holiday and diwali.festival_flag and "Diwali" in (diwali.holiday_name or "")
    rakhi = days[dt.date(2026, 8, 28)]  # optional holiday: festival, not a gazetted holiday
    assert rakhi.festival_flag and not rakhi.is_holiday and rakhi.holiday_name == "Raksha Bandhan"
    republic = days[dt.date(2026, 1, 26)]
    assert republic.is_holiday and not republic.festival_flag
    ordinary = days[dt.date(2026, 7, 7)]
    assert (ordinary.is_holiday, ordinary.festival_flag, ordinary.holiday_name) == (
        False,
        False,
        None,
    )


def test_calendar_rejects_reversed_range() -> None:
    with pytest.raises(ValueError, match="end must not be before start"):
        build_calendar(dt.date(2026, 2, 1), dt.date(2026, 1, 1))


# --- Sheet template (US-3, FR-3) ---------------------------------------------------------


def meta(tabs: list[tuple[str, int]], **log_extras: Any) -> dict[str, Any]:
    sheets_list = []
    for title, sheet_id in tabs:
        entry: dict[str, Any] = {"properties": {"title": title, "sheetId": sheet_id}}
        if title == sheets.LOG_TAB:
            entry.update(log_extras)
        sheets_list.append(entry)
    return {"sheets": sheets_list}


def test_tab_requests_rename_first_tab_and_add_missing() -> None:
    requests = tab_requests_for([("Sheet1", 0)])
    assert requests[0]["updateSheetProperties"]["properties"] == {
        "sheetId": 0,
        "title": sheets.LOG_TAB,
    }
    added = [r["addSheet"]["properties"]["title"] for r in requests[1:]]
    assert added == [sheets.ITEMS_TAB, sheets.HELP_TAB]


def tab_requests_for(tabs: list[tuple[str, int]]) -> list[dict[str, Any]]:
    return sheets.tab_requests(meta(tabs))


def test_tab_requests_are_empty_when_tabs_exist() -> None:
    tabs = [(sheets.LOG_TAB, 0), (sheets.ITEMS_TAB, 101), (sheets.HELP_TAB, 102)]
    assert tab_requests_for(tabs) == []


def find(requests: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    return [r[kind] for r in requests if kind in r]


def test_format_requests_validate_owner_columns() -> None:
    requests = sheets.format_requests(meta([(sheets.LOG_TAB, 7)]), BUSINESS)
    rules = {
        v["range"]["startColumnIndex"]: v["rule"]["condition"]
        for v in find(requests, "setDataValidation")
    }
    assert rules[sheets.COL["made"]]["type"] == "NUMBER_GREATER_THAN_EQ"
    left_formula = rules[sheets.COL["left"]]["values"][0]["userEnteredValue"]
    assert "E3<=D3" in left_formula and "E3=INT(E3)" in left_formula  # TC-4.2
    sold_formula = rules[sheets.COL["soldout"]]["values"][0]["userEnteredValue"]
    assert "TIME(8,0,0)" in sold_formula and "TIME(20,0,0)" in sold_formula  # TC-5.2
    assert rules[sheets.COL["closed"]]["type"] == "BOOLEAN"
    assert all(v["range"]["sheetId"] == 7 for v in find(requests, "setDataValidation"))
    protected = find(requests, "addProtectedRange")
    assert {p["protectedRange"]["range"].get("endColumnIndex") for p in protected} == {3, None}
    assert all(p["protectedRange"]["description"].startswith("prepwise:") for p in protected)


def test_format_requests_replace_earlier_prepwise_rules() -> None:
    existing = meta(
        [(sheets.LOG_TAB, 0)],
        conditionalFormats=[{}, {}],
        protectedRanges=[
            {"protectedRangeId": 11, "description": "prepwise: headers"},
            {"protectedRangeId": 12, "description": "owner's own protection"},
        ],
    )
    requests = sheets.format_requests(existing, BUSINESS)
    assert len(find(requests, "deleteConditionalFormatRule")) == 2
    assert find(requests, "deleteProtectedRange") == [{"protectedRangeId": 11}]


def test_value_updates_write_first_day_only_when_asked() -> None:
    with_rows = sheets.value_updates(BUSINESS, ITEMS, dt.date(2026, 12, 10))
    log_rows = with_rows[-1]
    assert log_rows["range"] == "'Daily log'!A3"
    assert log_rows["values"][1] == ["2026-12-10", "Pav", "", "", "", "", False]
    assert len(with_rows[1]["values"][0]) == len(sheets.COLUMNS)
    assert with_rows[2]["values"][1:] == [["Bun maska", 6], ["Pav", 12]]
    without = sheets.value_updates(BUSINESS, ITEMS, None)
    assert len(without) == len(with_rows) - 1


class FakeSheetsClient:
    def __init__(self, log_empty: bool) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.log_empty = log_empty
        self.tabs = [("Sheet1", 0)]

    def metadata(self, spreadsheet_id: str) -> dict[str, Any]:
        return meta(self.tabs)

    def batch_update(self, spreadsheet_id: str, requests: list[dict[str, Any]]) -> None:
        self.calls.append(("batch", requests))
        if any("addSheet" in r for r in requests):
            self.tabs = [(sheets.LOG_TAB, 0), (sheets.ITEMS_TAB, 101), (sheets.HELP_TAB, 102)]

    def clear(self, spreadsheet_id: str, a1_range: str) -> None:
        self.calls.append(("clear", a1_range))

    def is_log_empty(self, spreadsheet_id: str) -> bool:
        return self.log_empty

    def write_values(self, spreadsheet_id: str, data: list[dict[str, Any]]) -> None:
        self.calls.append(("values", data))


@pytest.mark.parametrize("log_empty", [True, False])
def test_setup_sheet_never_overwrites_logged_rows(log_empty: bool) -> None:
    client = FakeSheetsClient(log_empty)
    wrote = sheets.setup_sheet(client, "sheet", BUSINESS, ITEMS, dt.date(2026, 12, 10))  # type: ignore[arg-type]
    assert wrote is log_empty
    values = next(data for kind, data in client.calls if kind == "values")
    assert any(d["range"] == "'Daily log'!A3" for d in values) is log_empty
    assert ("clear", "'Items'!A2:B") in client.calls


# --- Sheets REST client ------------------------------------------------------------------


class FakeResponse:
    def __init__(self, status: int, body: dict[str, Any] | None = None) -> None:
        self.status_code = status
        self._body = body or {}
        self.content = b"{}" if body is not None else b""

    def json(self) -> dict[str, Any]:
        return self._body


class FakeSession:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.responses = responses
        self.requests: list[tuple[str, str, dict[str, Any]]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> FakeResponse:
        self.requests.append((method, url, kwargs))
        return self.responses.pop(0)


def make_client(responses: list[FakeResponse]) -> tuple[sheets.SheetsClient, FakeSession]:
    client = sheets.SheetsClient.__new__(sheets.SheetsClient)
    session = FakeSession(responses)
    client._session = session  # type: ignore[assignment]
    client._timeout = 5.0
    return client, session


def test_client_calls_the_right_endpoints() -> None:
    client, session = make_client(
        [FakeResponse(200, {"sheets": []}), FakeResponse(200, {}), FakeResponse(200, {})]
    )
    assert client.metadata("abc") == {"sheets": []}
    client.batch_update("abc", [{"x": 1}])
    client.batch_update("abc", [])  # no call for an empty batch
    client.write_values("abc", [{"range": "A1", "values": [[1]]}])
    methods_urls = [(m, u.rsplit("/", 1)[-1]) for m, u, _ in session.requests]
    assert methods_urls == [
        ("GET", "abc"),
        ("POST", "abc:batchUpdate"),
        ("POST", "values:batchUpdate"),
    ]
    assert all(kw["timeout"] == 5.0 for _, _, kw in session.requests)


def test_client_reports_status_without_body_details() -> None:
    body = {"error": {"status": "PERMISSION_DENIED", "message": "secret detail"}}
    client, _ = make_client([FakeResponse(403, body)])
    with pytest.raises(sheets.SheetsError, match="403 PERMISSION_DENIED") as err:
        client.metadata("abc")
    assert "secret detail" not in str(err.value)


def test_client_detects_empty_log() -> None:
    client, _ = make_client([FakeResponse(200, {}), FakeResponse(200, {"values": [["x"]]})])
    assert client.is_log_empty("abc") is True
    assert client.is_log_empty("abc") is False
