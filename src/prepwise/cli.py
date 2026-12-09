"""Command-line entry point: ``prepwise <command>``.

Commands are added stage by stage (migrate, onboard, ingest, run-nightly, backtest,
assign-experiment, report, export-powerbi, delete-business).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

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
    report("brevo_email", settings.brevo_api_key, lambda _: "key present; checked in Stage 6")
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


if __name__ == "__main__":  # pragma: no cover
    app()
