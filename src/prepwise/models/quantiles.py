"""Turn a point forecast into a demand quantile using that item's recent forecast errors."""

from __future__ import annotations

import pandas as pd

DEFAULT_WINDOW_DAYS = 56
DEFAULT_MIN_ERRORS = 14


def residual_quantile_offset(
    panel: pd.DataFrame,
    point: pd.Series,
    q: float,
    window: int = DEFAULT_WINDOW_DAYS,
    min_periods: int = DEFAULT_MIN_ERRORS,
) -> pd.Series:
    """q-quantile of past (actual − forecast) errors per item, using only days before t.

    Adding the result to ``point`` gives the q-quantile forecast for the newsvendor rule.
    Items without enough error history get an offset of 0 (the point forecast).
    """
    if not 0 < q < 1:
        raise ValueError("q must be between 0 and 1")
    errors = panel["demand"] - point
    past = errors.groupby(panel["item"], observed=True, sort=False).shift(1)
    offset = (
        past.groupby(panel["item"], observed=True, sort=False)
        .rolling(window, min_periods=min_periods)
        .quantile(q)
        .reset_index(level=0, drop=True)
        .reindex(panel.index)
    )
    return offset.fillna(0.0)
