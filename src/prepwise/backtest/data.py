"""Load a public bakery dataset into the item-day panel used by the backtest (DuckDB)."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import resources
from pathlib import Path

import duckdb
import pandas as pd

SQL_PACKAGE = "prepwise.sql"


@dataclass(frozen=True)
class BakeryData:
    """Item-day panel plus prices, intraday slots and data-quality counts.

    ``panel`` has one row per item × calendar day, sorted by item then date, with
    columns item (category), date, is_open, sold_qty (NaN when closed), last_sale_minute.
    """

    panel: pd.DataFrame
    prices: pd.DataFrame
    slots: pd.DataFrame
    quality: dict[str, int]


def _read_sql(name: str) -> str:
    return resources.files(SQL_PACKAGE).joinpath(name).read_text(encoding="utf-8")


def load_french_bakery(csv_path: Path) -> BakeryData:
    """Run the staging/core SQL over the French bakery CSV and return the panel."""
    if not csv_path.is_file():
        raise FileNotFoundError(f"dataset not found: {csv_path}")
    con = duckdb.connect()
    try:
        raw = con.read_csv(str(csv_path), header=True, all_varchar=True)
        raw.create_view("raw_sales")
        con.execute(_read_sql("backtest_french_bakery.sql"))
        panel = con.sql(
            'SELECT item, "date", is_open, sold_qty, last_sale_minute FROM core_item_day'
        ).df()
        prices = con.sql("SELECT item, unit_price_eur FROM item_prices ORDER BY item").df()
        slots = con.sql("SELECT item, slot_minute, qty FROM item_slot_sales").df()
        dq_row = con.sql("SELECT * FROM dq_summary").df().iloc[0]
    finally:
        con.close()

    panel["item"] = panel["item"].astype("category")
    panel["date"] = pd.to_datetime(panel["date"])
    panel = panel.sort_values(["item", "date"], kind="stable").reset_index(drop=True)
    quality = {str(k): int(v) for k, v in dq_row.items()}
    return BakeryData(panel=panel, prices=prices, slots=slots, quality=quality)
