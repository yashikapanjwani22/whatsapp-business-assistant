from pathlib import Path

import pytest
from typer.testing import CliRunner

from prepwise import __version__
from prepwise.cli import app
from prepwise.config import get_settings

runner = CliRunner()


def test_version() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_check_config_never_prints_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PREPWISE_DATABASE_URL", "postgresql://user:hunter2@db/x")
    get_settings.cache_clear()
    try:
        result = runner.invoke(app, ["check-config"])
    finally:
        get_settings.cache_clear()
    assert result.exit_code == 0
    assert "database: configured" in result.stdout
    assert "hunter2" not in result.stdout


def test_backtest_command_writes_aggregates(bakery_csv: Path, tmp_path: Path) -> None:
    out = tmp_path / "bt"
    result = runner.invoke(
        app,
        [
            "backtest",
            "--csv",
            str(bakery_csv),
            "--out",
            str(out),
            "--test-days",
            "14",
            "--warmup-days",
            "14",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "BACKTEST (public data)" in result.stdout
    assert "chosen:" in result.stdout
    assert (out / "summary.csv").is_file()
    assert (out / "per_item.csv").is_file()
