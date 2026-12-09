"""Onboarding commands end to end against Postgres (throwaway schema, rolled back)."""

import contextlib
import datetime as dt
from pathlib import Path
from typing import Any

import psycopg
import pytest
from typer.testing import CliRunner

from prepwise import cli, db, sheets
from prepwise.calendar_data import build_calendar, upsert_calendar
from prepwise.config import Settings
from prepwise.onboarding import BusinessIn, create_business, rotate_token

pytestmark = pytest.mark.db
runner = CliRunner()

ITEMS_CSV = "name,unit_price,unit_cost,salvage_value,batch_size\nPav,20,8,2,12\nBad,5,9,0,1\n"


@pytest.fixture
def cli_db(conn: psycopg.Connection, monkeypatch: pytest.MonkeyPatch) -> psycopg.Connection:
    """Run CLI commands on the test connection without closing it."""
    monkeypatch.setattr(cli, "_connect", lambda: contextlib.nullcontext(conn))
    monkeypatch.setattr(
        cli,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            app_url="https://owner.example",
            google_service_account_json='{"fake": true}',
        ),
    )
    return conn


def owner_sees(conn: psycopg.Connection, token: str) -> int:
    with conn.transaction():
        db.as_owner(conn, token)
        row = conn.execute("select count(*) from businesses").fetchone()
        conn.execute("reset role")
    return int(row[0]) if row else 0


def onboard(tmp_path: Path, *extra: str) -> Any:
    items = tmp_path / "items.csv"
    items.write_text(ITEMS_CSV, encoding="utf-8")
    args = ["onboard", "--code", "P1-bakery-pune", "--type", "bakery", "--city", "Pune"]
    args += ["--opens", "08:00", "--closes", "20:00", "--items", str(items), *extra]
    return runner.invoke(cli.app, args)


def link_token(output: str) -> str:
    line = next(x for x in output.splitlines() if "owner.example" in x)
    return line.strip().split("?b=", 1)[1]


def test_onboard_creates_business_items_and_working_link(
    cli_db: psycopg.Connection, tmp_path: Path
) -> None:
    result = onboard(tmp_path)
    assert result.exit_code == 0, result.output
    assert "items: 1 saved, 1 rejected" in result.output
    assert "line 3 (Bad)" in result.output
    token = link_token(result.output)
    row = cli_db.execute(
        "select status::text, owner_link_token_hash from businesses where code = 'P1-bakery-pune'"
    ).fetchone()
    assert row == ("onboarding", db.hash_token(token))  # TC-1.1, TC-3.2: only the hash is stored
    assert owner_sees(cli_db, token) == 1


def test_onboard_refuses_duplicates_and_bad_input(
    cli_db: psycopg.Connection, tmp_path: Path
) -> None:
    assert onboard(tmp_path).exit_code == 0
    again = onboard(tmp_path)
    assert again.exit_code == 1 and "already exists" in again.output
    bad = runner.invoke(
        cli.app,
        [
            "onboard",
            "--code",
            "P2-x",
            "--type",
            "bakery",
            "--city",
            "Pune",
            "--opens",
            "20:00",
            "--closes",
            "08:00",
        ],
    )
    assert bad.exit_code == 1 and "closing time" in bad.output


def test_rotate_link_kills_the_old_link(cli_db: psycopg.Connection, tmp_path: Path) -> None:
    old = link_token(onboard(tmp_path).output)
    result = runner.invoke(cli.app, ["rotate-link", "--code", "P1-bakery-pune"])
    assert result.exit_code == 0
    new = link_token(result.output)
    assert new != old
    assert owner_sees(cli_db, old) == 0  # TC-21.2
    assert owner_sees(cli_db, new) == 1
    missing = runner.invoke(cli.app, ["rotate-link", "--code", "nope"])
    assert missing.exit_code == 1 and "no business" in missing.output


def test_add_items_updates_by_name(cli_db: psycopg.Connection, tmp_path: Path) -> None:
    onboard(tmp_path)
    update = tmp_path / "update.csv"
    update.write_text("name,unit_price,unit_cost\nPav,22,8\nBun,15,5\n", encoding="utf-8")
    result = runner.invoke(
        cli.app, ["add-items", "--code", "P1-bakery-pune", "--items", str(update)]
    )
    assert result.exit_code == 0 and "items: 2 saved, 0 rejected" in result.output
    rows = cli_db.execute("select name, unit_price from items order by name").fetchall()
    assert [(n, float(p)) for n, p in rows] == [("Bun", 15.0), ("Pav", 22.0)]
    missing = runner.invoke(cli.app, ["add-items", "--code", "nope", "--items", str(update)])
    assert missing.exit_code == 1


def test_load_calendar_is_idempotent(cli_db: psycopg.Connection) -> None:
    args = ["load-calendar", "--start", "2026-11-01", "--end", "2026-11-30"]
    for _ in range(2):
        result = runner.invoke(cli.app, args)
        assert result.exit_code == 0 and "calendar: 30 days" in result.output
    row = cli_db.execute(
        "select count(*), count(*) filter (where festival_flag) from calendar"
    ).fetchone()
    assert row == (30, 4)  # Diwali, Naraka Chaturdashi (same day), Govardhan, Bhai Duj, Chhath


def test_calendar_rows_respect_constraints(conn: psycopg.Connection) -> None:
    days = build_calendar(dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    assert upsert_calendar(conn, days) == 365
    weekday = conn.execute("select weekday from calendar where date = '2026-12-07'").fetchone()
    assert weekday == (1,)  # ISO Monday


class RecordingClient:
    def __init__(self, *args: object) -> None:
        self.calls: list[str] = []


def test_setup_sheet_command(
    cli_db: psycopg.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    onboard(tmp_path)
    seen: dict[str, Any] = {}

    def fake_setup(client: object, sheet_id: str, business: Any, items: Any, day: Any) -> bool:
        seen.update(sheet_id=sheet_id, business=business, items=items, day=day)
        return True

    monkeypatch.setattr(sheets, "SheetsClient", RecordingClient)
    monkeypatch.setattr(sheets, "setup_sheet", fake_setup)
    result = runner.invoke(
        cli.app,
        [
            "setup-sheet",
            "--code",
            "P1-bakery-pune",
            "--sheet-id",
            "abc123",
            "--first-day",
            "2026-12-10",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "1 items, first day 2026-12-10 written" in result.output
    assert seen["items"] == [("Pav", 12)]
    assert seen["business"].open_time == dt.time(8, 0)
    stored = cli_db.execute("select sheet_id from businesses").fetchone()
    assert stored == ("abc123",)


def test_setup_sheet_reports_sharing_problems(
    cli_db: psycopg.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    onboard(tmp_path)

    def denied(*args: object) -> bool:
        raise sheets.SheetsError("Sheets API 403 PERMISSION_DENIED")

    monkeypatch.setattr(sheets, "SheetsClient", RecordingClient)
    monkeypatch.setattr(sheets, "setup_sheet", denied)
    result = runner.invoke(cli.app, ["setup-sheet", "--code", "P1-bakery-pune", "--sheet-id", "x"])
    assert result.exit_code == 1
    assert "shared with the service account" in result.output


def test_setup_sheet_needs_items(cli_db: psycopg.Connection) -> None:
    create_business(
        cli_db,
        BusinessIn(
            code="P5-cafe-pune", type="cafe", city="Pune", open_time="09:00", close_time="21:00"
        ),
    )
    result = runner.invoke(cli.app, ["setup-sheet", "--code", "P5-cafe-pune", "--sheet-id", "x"])
    assert result.exit_code == 1 and "add items first" in result.output


def test_rotate_token_unknown_code(conn: psycopg.Connection) -> None:
    with pytest.raises(LookupError):
        rotate_token(conn, "missing")
