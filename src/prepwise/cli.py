"""Command-line entry point: ``prepwise <command>``.

Commands are added stage by stage (migrate, onboard, ingest, run-nightly, backtest,
assign-experiment, report, export-powerbi, delete-business).
"""

from __future__ import annotations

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


if __name__ == "__main__":  # pragma: no cover
    app()
