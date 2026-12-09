"""AutoETS (weekly seasonality) via statsforecast, as rolling next-day forecasts."""

from __future__ import annotations

import pandas as pd
from statsforecast import StatsForecast
from statsforecast.models import AutoETS

from prepwise.models.baselines import same_weekday_last_week


def _fill_closed_days(panel: pd.DataFrame) -> pd.Series:
    """ETS needs a gap-free series: closed days get last week's value, else the item mean."""
    filled = panel["demand"].fillna(same_weekday_last_week(panel))
    item_mean = panel.groupby("item", observed=True, sort=False)["demand"].transform("mean")
    return filled.fillna(item_mean).fillna(0.0)


def ets_forecasts(
    panel: pd.DataFrame, first_target: pd.Timestamp, refit_every: int = 7
) -> pd.Series:
    """One-day-ahead AutoETS forecasts for every day from ``first_target`` to the panel end.

    The model is refitted every ``refit_every`` days and updated with actuals in between.
    Returns a series aligned to ``panel`` (NaN before ``first_target``), clipped at 0.
    """
    last = panel["date"].max()
    n_windows = int((last - first_target).days) + 1
    if n_windows < 1:
        raise ValueError("first_target is after the end of the panel")
    df = pd.DataFrame(
        {
            "unique_id": panel["item"].astype(str),
            "ds": panel["date"],
            "y": _fill_closed_days(panel).astype(float),
        }
    )
    sf = StatsForecast(models=[AutoETS(season_length=7)], freq="D", n_jobs=1)
    cv = sf.cross_validation(df=df, h=1, step_size=1, n_windows=n_windows, refit=refit_every)
    cv = cv.rename(columns={"unique_id": "item_str", "ds": "date", "AutoETS": "ets"})
    keys = pd.DataFrame({"item_str": df["unique_id"], "date": df["ds"]})
    merged = keys.merge(cv[["item_str", "date", "ets"]], on=["item_str", "date"], how="left")
    merged.index = panel.index
    return merged["ets"].clip(lower=0.0)
