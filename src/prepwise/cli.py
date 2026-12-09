"""Command-line entry point: ``prepwise <command>``.

Commands are added stage by stage (migrate, onboard, ingest, run-nightly, backtest,
assign-experiment, report, export-powerbi, delete-business).
"""

from __future__ import annotations

from pathlib import Path

import typer

from prepwise import __version__
from prepwise.config import get_settings

app = typer.Typer(help="Prepwise: demand planning for small food businesses.", no_args_is_help=True)


@app.command()
def version() -> None:
    """Print the installed Prepwise version."""
    typer.echo(__version__)


@app.command()
def check_config() -> None:
    """Validate settings and report which services are configured (never prints secrets)."""
    settings = get_settings()
    services = {
        "database": settings.database_url is not None,
        "google_sheets": settings.google_service_account_json is not None,
        "brevo_email": settings.brevo_api_key is not None,
    }
    typer.echo(f"environment: {settings.environment.value}")
    typer.echo(f"timezone: {settings.timezone}")
    for name, ok in services.items():
        typer.echo(f"{name}: {'configured' if ok else 'not configured'}")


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
