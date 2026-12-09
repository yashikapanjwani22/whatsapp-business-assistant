"""Keep the BA documents consistent: traceability holds and the Jira CSV matches the stories."""

import csv
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import build_jira_csv  # noqa: E402
import check_traceability  # noqa: E402


def test_traceability_has_no_problems() -> None:
    assert check_traceability.problems() == []


def test_jira_csv_is_up_to_date() -> None:
    with build_jira_csv.OUT.open(encoding="utf-8", newline="") as f:
        on_disk = list(csv.reader(f))
    assert on_disk[0] == build_jira_csv.COLUMNS
    assert on_disk[1:] == build_jira_csv.build_rows(), "re-run scripts/build_jira_csv.py"
