"""Baseline next-day forecasts on an item × calendar-day panel.

Panel contract (checked by ``validate_panel``): one row per item × calendar day, sorted by
item then date, with a ``demand`` column that is NaN on closed days. Every forecast for
day t uses only data up to day t−1, so all baselines are safe to use in a backtest.
"""

from __future__ import annotations

import pandas as pd

REQUIRED_COLUMNS = ("item", "date", "demand")


def validate_panel(panel: pd.DataFrame) -> None:
    missing = [c for c in REQUIRED_COLUMNS if c not in panel.columns]
    if missing:
        raise ValueError(f"panel is missing columns: {missing}")
    steps = panel.groupby("item", observed=True, sort=False)["date"].diff().dropna()
    if not (steps == pd.Timedelta(days=1)).all():
        raise ValueError("panel must be sorted by item, date with one row per calendar day")


def _demand_by_item(panel: pd.DataFrame) -> pd.core.groupby.SeriesGroupBy:
    return panel.groupby("item", observed=True, sort=False)["demand"]


def _rolling_by_item(
    panel: pd.DataFrame, values: pd.Series, window: int, min_periods: int
) -> pd.Series:
    rolled = (
        values.groupby(panel["item"], observed=True, sort=False)
        .rolling(window, min_periods=min_periods)
        .mean()
    )
    return rolled.reset_index(level=0, drop=True).reindex(panel.index)


def same_weekday_last_week(panel: pd.DataFrame) -> pd.Series:
    """Demand on the same weekday last week (two weeks back if that day was closed)."""
    by_item = _demand_by_item(panel)
    return by_item.shift(7).fillna(by_item.shift(14))


def mean_last_4_weekdays(panel: pd.DataFrame) -> pd.Series:
    """Mean demand on the same weekday over the last 4 weeks (closed days skipped)."""
    by_item = _demand_by_item(panel)
    lags = pd.concat([by_item.shift(k) for k in (7, 14, 21, 28)], axis=1)
    return lags.mean(axis=1, skipna=True)


def moving_average_7(panel: pd.DataFrame) -> pd.Series:
    """Mean demand over the previous 7 calendar days (closed days skipped, needs >= 3 open)."""
    previous = _demand_by_item(panel).shift(1)
    return _rolling_by_item(panel, previous, window=7, min_periods=3)


def gut_feel(panel: pd.DataFrame, buffer: float = 0.15) -> pd.Series:
    """Proxy for an owner's habit: same weekday last week plus a flat safety buffer.

    The default 15% is the midpoint of the 10-20% extra that most surveyed Mumbai
    restaurant owners say they prepare (research/secondary-evidence.md, E01). ASSUMPTION.
    """
    if buffer < 0:
        raise ValueError("buffer must be >= 0")
    return same_weekday_last_week(panel) * (1.0 + buffer)
