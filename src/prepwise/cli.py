"""Command-line entry point: ``prepwise <command>``.

Commands are added stage by stage (migrate, onboard, ingest, run-nightly, backtest,
assign-experiment, report, export-powerbi, delete-business).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from pathlib import Path

import psycopg
import typer
from pydantic import SecretStr

from prepwise import __version__, connectivity
from prepwise.config import get_settings
from prepwise.connectivity import ServiceCheckError

app = typer.Typer(help="Prepwise: demand planning for small food businesses.", no_args_is_help=True)


@app.command()
def version() -> None:
    """Print the installed Prepwise version."""
    typer.echo(__version__)


@app.command()
def check_config(
    live: bool = typer.Option(False, "--live", help="Also connect to each configured service."),
) -> None:
    """Validate settings and report which services are configured (never prints secrets)."""
    settings = get_settings()
    typer.echo(f"environment: {settings.environment.value}")
    typer.echo(f"timezone: {settings.timezone}")
    failed = False

    def report(name: str, secret: SecretStr | None, check: Callable[[SecretStr], str]) -> None:
        nonlocal failed
        if secret is None:
            typer.echo(f"{name}: not configured")
            return
        if not live:
            typer.echo(f"{name}: configured")
            return
        try:
            typer.echo(f"{name}: OK ({check(secret)})")
        except ServiceCheckError as exc:
            failed = True
            typer.echo(f"{name}: FAILED ({exc})")

    timeout = settings.http_timeout_s
    report(
        "database",
        settings.database_url,
        lambda s: f"Postgres {connectivity.check_database(s, timeout)}",
    )
    report(
        "google_sheets",
        settings.google_service_account_json,
        lambda s: connectivity.check_google(s, timeout),
    )
    report(
        "brevo_email",
        settings.brevo_api_key,
        lambda s: connectivity.check_brevo(s, settings.brevo_sender_email, timeout),
    )
    if failed:
        raise typer.Exit(code=1)


@app.command()
def migrate(
    dry_run: bool = typer.Option(False, "--dry-run", help="List pending migrations only."),
) -> None:
    """Apply pending SQL migrations from supabase/migrations to the configured database."""
    from prepwise import db

    settings = get_settings()
    migrations = db.load_migrations()
    try:
        with db.connect(settings.require_database(), settings.http_timeout_s) as conn:
            if dry_run:
                todo = db.pending(conn, migrations)
                typer.echo(", ".join(m.name for m in todo) or "nothing to apply")
                return
            applied = db.migrate(conn, migrations)
    except db.MigrationError as exc:
        typer.echo(f"migration error: {exc}", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"applied: {', '.join(applied)}" if applied else "already up to date")


@app.command()
def backtest(
    csv: Path = typer.Option(
        Path("data/raw/french_bakery/Bakery sales.csv"), help="French bakery sales CSV"
    ),
    out: Path = typer.Option(Path("data/warehouse/backtest"), help="Folder for result CSVs"),
    test_days: int = typer.Option(182, min=7),
    warmup_days: int = typer.Option(56, min=14),
) -> None:
    """Run the BACKTEST (public data) and write aggregate results (no raw rows)."""
    from prepwise.backtest.data import load_french_bakery
    from prepwise.backtest.run import BacktestConfig, run_backtest

    result = run_backtest(
        load_french_bakery(csv), BacktestConfig(test_days=test_days, warmup_days=warmup_days)
    )
    out.mkdir(parents=True, exist_ok=True)
    result.summary.to_csv(out / "summary.csv", index=False)
    result.per_item.to_csv(out / "per_item.csv")
    typer.echo(f"BACKTEST (public data) {result.test_start.date()} to {result.test_end.date()}")
    for row in result.summary.itertuples():
        typer.echo(
            f"{row.method:16s} Rs lost/item-day {row.money_lost_per_item_day:8.1f} "
            f"({row.pct_change_vs_gut_feel:+.1f}% vs gut feel)"
        )
    typer.echo(f"chosen: {result.chosen_method}")


def _connect() -> psycopg.Connection:
    from prepwise import db

    settings = get_settings()
    return db.connect(settings.require_database(), settings.http_timeout_s)


def _print_link(token: str, what: str) -> None:
    from prepwise.onboarding import owner_link

    typer.echo(f"{what}. Owner link (shown once; send it to the owner, don't store it):")
    typer.echo(f"  {owner_link(get_settings().app_url, token)}")


@app.command("load-calendar")
def load_calendar(
    start: str = typer.Option("2024-01-01", help="First date (YYYY-MM-DD)."),
    end: str = typer.Option("2027-12-31", help="Last date (YYYY-MM-DD)."),
) -> None:
    """Load India public holidays and festival flags into the calendar table."""
    from prepwise.calendar_data import build_calendar, upsert_calendar

    days = build_calendar(dt.date.fromisoformat(start), dt.date.fromisoformat(end))
    with _connect() as conn:
        written = upsert_calendar(conn, days)
    holidays_n = sum(d.is_holiday for d in days)
    festivals_n = sum(d.festival_flag for d in days)
    typer.echo(f"calendar: {written} days ({holidays_n} holidays, {festivals_n} festival days)")


@app.command()
def onboard(
    code: str = typer.Option(..., help="Business code, e.g. P1-bakery-pune. No names."),
    business_type: str = typer.Option(..., "--type", help="bakery|cafe|sweet_shop|cloud_kitchen"),
    city: str = typer.Option(...),
    opens: str = typer.Option(..., help="Opening time, HH:MM."),
    closes: str = typer.Option(..., help="Closing time, HH:MM."),
    items_csv: Path | None = typer.Option(None, "--items", help="Item catalogue CSV."),
    demo: bool = typer.Option(False, help="Mark as the public demo business."),
) -> None:
    """Create a business (status 'onboarding'), optionally load items, and print the owner link."""
    from pydantic import ValidationError

    from prepwise.onboarding import BusinessIn, create_business

    try:
        business = BusinessIn(
            code=code,
            type=business_type,  # type: ignore[arg-type]
            city=city,
            open_time=dt.time.fromisoformat(opens),
            close_time=dt.time.fromisoformat(closes),
            is_demo=demo,
        )
    except (ValidationError, ValueError) as exc:
        typer.echo(f"invalid business: {exc}", err=True)
        raise typer.Exit(code=1) from None
    with _connect() as conn:
        try:
            business_uuid, token = create_business(conn, business)
        except psycopg.errors.UniqueViolation:
            typer.echo(f"business {code} already exists (use rotate-link for a new link)", err=True)
            raise typer.Exit(code=1) from None
        if items_csv is not None:
            _load_items(conn, business_uuid, items_csv)
    _print_link(token, f"created {code}")


def _load_items(conn: psycopg.Connection, business_uuid: object, path: Path) -> None:
    from prepwise.onboarding import parse_items_csv, upsert_items

    items, errors = parse_items_csv(path)
    written = upsert_items(conn, business_uuid, items)  # type: ignore[arg-type]
    typer.echo(f"items: {written} saved, {len(errors)} rejected")
    for e in errors:
        typer.echo(f"  line {e.line} ({e.name or '?'}): {e.message}")


@app.command("add-items")
def add_items(
    code: str = typer.Option(..., help="Business code."),
    items_csv: Path = typer.Option(..., "--items", help="Item catalogue CSV."),
) -> None:
    """Add or update items from a CSV (name, unit_price, unit_cost, salvage_value, ...)."""
    from prepwise.onboarding import business_id

    with _connect() as conn:
        try:
            business_uuid = business_id(conn, code)
        except LookupError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(code=1) from None
        _load_items(conn, business_uuid, items_csv)


@app.command("rotate-link")
def rotate_link(code: str = typer.Option(..., help="Business code.")) -> None:
    """Issue a new owner link; the old one stops working at once."""
    from prepwise.onboarding import rotate_token

    with _connect() as conn:
        try:
            token = rotate_token(conn, code)
        except LookupError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(code=1) from None
    _print_link(token, f"rotated link for {code}")


@app.command("setup-sheet")
def setup_sheet(
    code: str = typer.Option(..., help="Business code."),
    sheet_id: str = typer.Option(..., help="Spreadsheet ID from the Sheet's URL."),
    first_day: str | None = typer.Option(None, help="First log date (default: today)."),
) -> None:
    """Format a Sheet shared with the service account as the owner's daily log (FR-3)."""
    from prepwise import sheets
    from prepwise.onboarding import active_items, business_id

    settings = get_settings()
    if settings.google_service_account_json is None:
        typer.echo("PREPWISE_GOOGLE_SERVICE_ACCOUNT_JSON is not set", err=True)
        raise typer.Exit(code=1)
    with _connect() as conn:
        try:
            business_uuid = business_id(conn, code)
        except LookupError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(code=1) from None
        hours = conn.execute(
            "select open_time, close_time from businesses where id = %s", (business_uuid,)
        ).fetchone()
        if hours is None:  # pragma: no cover - the id was just looked up
            raise typer.Exit(code=1)
        item_rows = conn.execute(
            "select name, batch_size from items where business_id = %s and active order by name",
            (business_uuid,),
        ).fetchall()
        if not active_items(conn, business_uuid):
            typer.echo("add items first (prepwise add-items)", err=True)
            raise typer.Exit(code=1)
        client = sheets.SheetsClient(settings.google_service_account_json, settings.http_timeout_s)
        day = dt.date.fromisoformat(first_day) if first_day else dt.date.today()
        try:
            wrote_rows = sheets.setup_sheet(
                client,
                sheet_id,
                sheets.SheetBusiness(code, hours[0], hours[1]),
                [(r[0], r[1]) for r in item_rows],
                day,
            )
        except sheets.SheetsError as exc:
            typer.echo(f"{exc}. Is the Sheet shared with the service account as Editor?", err=True)
            raise typer.Exit(code=1) from None
        with conn.transaction():
            conn.execute(
                "update businesses set sheet_id = %s where id = %s", (sheet_id, business_uuid)
            )
    rows_note = f"first day {day} written" if wrote_rows else "existing rows kept"
    typer.echo(f"sheet ready for {code}: {len(item_rows)} items, {rows_note}")


if __name__ == "__main__":  # pragma: no cover
    app()
