"""Shared fixtures. Fixture data here is generated test input, not a result of any kind."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg
import pytest
from psycopg import sql

from prepwise import db

FIXTURE_ITEMS = {"CROISSANT": "1,20 €", "BAGUETTE": "0,90 €", "TARTELETTE": "3,50 €"}


@pytest.fixture(scope="session")
def bakery_csv(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A small CSV in the French bakery dataset's format: 3 regular items over 120 days,
    weekly pattern, some closed Wednesdays, one excluded drink, one rare item,
    one return (negative quantity) and one junk '.' row."""
    rng = np.random.default_rng(42)
    rows: list[tuple[str, str, float, str, float, str]] = []
    ticket = 1000.0
    for day in pd.date_range("2022-01-03", periods=120, freq="D"):
        if day.dayofweek == 2 and day.isocalendar().week % 2 == 0:
            continue  # closed some Wednesdays
        weekend = 1.6 if day.dayofweek >= 5 else 1.0
        for item, price in FIXTURE_ITEMS.items():
            base = {"CROISSANT": 20, "BAGUETTE": 40, "TARTELETTE": 5}[item]
            units = int(rng.poisson(base * weekend))
            for _ in range(units):
                minute = int(rng.integers(7 * 60, 19 * 60))
                rows.append(
                    (
                        str(day.date()),
                        f"{minute // 60:02d}:{minute % 60:02d}",
                        ticket,
                        item,
                        1.0,
                        price,
                    )
                )
                ticket += 1
        rows.append((str(day.date()), "12:00", ticket, "BOISSON 33CL", 2.0, "1,50 €"))
        if day.day == 1:
            rows.append((str(day.date()), "10:00", ticket, "GATEAU RARE", 1.0, "20,00 €"))
    rows.append(("2022-02-01", "09:00", ticket, "BAGUETTE", -1.0, "0,90 €"))
    rows.append(("2022-02-01", "09:00", ticket, ".", 1.0, "0,00 €"))

    df = pd.DataFrame(
        rows, columns=["date", "time", "ticket_number", "article", "Quantity", "unit_price"]
    )
    path = tmp_path_factory.mktemp("data") / "Bakery sales.csv"
    df.to_csv(path, index=True)
    return path


@pytest.fixture
def small_panel() -> pd.DataFrame:
    """Item × calendar-day panel: 2 items, 60 days, weekly pattern, two closed days."""
    dates = pd.date_range("2022-01-03", periods=60, freq="D")
    frames = []
    for item, level in (("A", 10.0), ("B", 30.0)):
        demand = level + 5.0 * (dates.dayofweek >= 5)
        frames.append(pd.DataFrame({"item": item, "date": dates, "demand": demand.astype(float)}))
    panel = pd.concat(frames, ignore_index=True)
    panel.loc[panel["date"].isin([dates[16], dates[30]]), "demand"] = np.nan
    panel["item"] = panel["item"].astype("category")
    return panel


@pytest.fixture
def conn() -> Iterator[psycopg.Connection]:
    """All migrations in a fresh schema, inside a transaction that is always rolled back."""
    url = os.environ.get("PREPWISE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("PREPWISE_TEST_DATABASE_URL not set")
    with (
        psycopg.connect(url, prepare_threshold=None) as connection,
        connection.transaction(force_rollback=True),
    ):
        schema = f"test_{uuid.uuid4().hex[:10]}"
        connection.execute(sql.SQL("create schema {}").format(sql.Identifier(schema)))
        connection.execute("select set_config('search_path', %s, true)", (schema,))
        db.migrate(connection, db.load_migrations())
        yield connection
