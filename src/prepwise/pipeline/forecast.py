"""Next-day demand forecasts for one business (FR-7), as the backtest chose them.

* Items with >= 14 days of demand history: AutoETS (weekly season), fitted once per
  business per night across all its items.
* Newer items: "same weekday last week" (else the mean of what exists), flagged as new.

The newsvendor quantity needs the critical-ratio quantile, not the mean. As in the
backtest, it is the point forecast plus the q-quantile of the item's recent one-step
errors (here ETS's in-sample one-step errors over the last 56 days, at least 14 of them).
With fewer errors the offset is 0 and the point forecast is used.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd

from prepwise.models.ets import fill_closed_days
from prepwise.models.quantiles import DEFAULT_MIN_ERRORS, DEFAULT_WINDOW_DAYS

MIN_HISTORY_DAYS = 14
ETS_MODEL = "auto_ets"
NEW_ITEM_MODEL = "same_weekday_last_week"


@dataclass(frozen=True)
class ItemForecast:
    item_id: uuid.UUID
    model: str
    history_days: int
    point: float | None  # None: no history at all
    quantile: float | None  # point + error quantile at the item's critical ratio
    p10: float | None = None
    p50: float | None = None
    p90: float | None = None

    @property
    def is_new(self) -> bool:
        return self.model != ETS_MODEL


def build_panel(history: pd.DataFrame, cutoff: dt.date, closed_days: set[dt.date]) -> pd.DataFrame:
    """Item × calendar-day panel from each item's first log to ``cutoff``.

    ``history`` has columns item_id, log_date, demand. Days with no log, and closed days,
    get NaN demand (the panel contract in ``prepwise.models.baselines``).
    """
    frames = []
    end = pd.Timestamp(cutoff)
    closed = {pd.Timestamp(d) for d in closed_days}
    for item_id, group in history.groupby("item_id", sort=True):
        dates = pd.date_range(pd.Timestamp(group["log_date"].min()), end, freq="D")
        if dates.empty:
            continue
        values = pd.Series(group["demand"].to_numpy(float), index=pd.to_datetime(group["log_date"]))
        demand = values.reindex(dates)
        demand[dates.isin(list(closed))] = np.nan
        frames.append(pd.DataFrame({"item": item_id, "date": dates, "demand": demand.to_numpy()}))
    if not frames:
        return pd.DataFrame({"item": [], "date": pd.to_datetime([]), "demand": []})
    return pd.concat(frames, ignore_index=True)


def _error_quantiles(errors: np.ndarray, qs: Mapping[str, float]) -> dict[str, float] | None:
    recent = errors[~np.isnan(errors)][-DEFAULT_WINDOW_DAYS:]
    if recent.size < DEFAULT_MIN_ERRORS:
        return None
    return {k: float(np.quantile(recent, q)) for k, q in qs.items()}


def _bands(point: float, offsets: dict[str, float] | None) -> tuple[float | None, ...]:
    if offsets is None:
        return None, point, None
    values = sorted(max(point + offsets[k], 0.0) for k in ("p10", "p50", "p90"))
    return values[0], values[1], values[2]


def _new_item_forecast(
    item_id: uuid.UUID, series: pd.Series, target: dt.date, history_days: int
) -> ItemForecast:
    observed = series.dropna()
    point: float | None = None
    for weeks in (1, 2, 3, 4):
        day = pd.Timestamp(target - dt.timedelta(weeks=weeks))
        if day in observed.index:
            point = float(observed[day])
            break
    if point is None and not observed.empty:
        point = float(observed.mean())
    return ItemForecast(item_id, NEW_ITEM_MODEL, history_days, point, point, None, point, None)


def forecast_business(
    panel: pd.DataFrame,
    target: dt.date,
    critical_ratios: Mapping[uuid.UUID, float],
) -> dict[uuid.UUID, ItemForecast]:
    """Forecast ``target`` for every item in the panel (the panel must end the day before)."""
    out: dict[uuid.UUID, ItemForecast] = {}
    if panel.empty:
        return out
    last = panel["date"].max()
    horizon = (pd.Timestamp(target) - last).days
    if horizon < 1:
        raise ValueError("target must be after the last panel date")
    counts = panel.groupby("item", sort=False)["demand"].count()
    mature = [i for i, n in counts.items() if n >= MIN_HISTORY_DAYS]
    for item_id, n in counts.items():
        if item_id not in mature:
            series = panel.loc[panel["item"] == item_id].set_index("date")["demand"]
            out[item_id] = _new_item_forecast(item_id, series, target, int(n))
    if mature:
        out.update(_ets(panel[panel["item"].isin(mature)], target, horizon, critical_ratios))
    return out


def _ets(
    panel: pd.DataFrame,
    target: dt.date,
    horizon: int,
    critical_ratios: Mapping[uuid.UUID, float],
) -> dict[uuid.UUID, ItemForecast]:
    from statsforecast import StatsForecast
    from statsforecast.models import AutoETS

    panel = panel.sort_values(["item", "date"]).reset_index(drop=True)
    ids = {str(i): i for i in panel["item"].unique()}
    df = pd.DataFrame(
        {
            "unique_id": panel["item"].astype(str),
            "ds": panel["date"],
            "y": fill_closed_days(panel).astype(float),
        }
    )
    sf = StatsForecast(models=[AutoETS(season_length=7)], freq="D", n_jobs=1)
    forecast = sf.forecast(df=df, h=horizon, fitted=True)
    fitted = sf.forecast_fitted_values()
    at_target = forecast[forecast["ds"] == pd.Timestamp(target)].set_index("unique_id")["AutoETS"]
    # One-step errors only where demand was really observed (not on filled-in days).
    observed = panel["demand"].to_numpy(float)
    aligned = df[["unique_id", "ds"]].merge(
        fitted[["unique_id", "ds", "AutoETS"]], on=["unique_id", "ds"], how="left"
    )
    errors = observed - aligned["AutoETS"].to_numpy(float)
    out: dict[uuid.UUID, ItemForecast] = {}
    for key, item_id in ids.items():
        mask = (df["unique_id"] == key).to_numpy()
        point = max(float(at_target[key]), 0.0)
        q = critical_ratios[item_id]
        offsets = _error_quantiles(errors[mask], {"cr": q, "p10": 0.1, "p50": 0.5, "p90": 0.9})
        quantile = max(point + offsets["cr"], 0.0) if offsets else point
        p10, p50, p90 = _bands(point, offsets)
        history = int(np.count_nonzero(~np.isnan(observed[mask])))
        out[item_id] = ItemForecast(item_id, ETS_MODEL, history, point, quantile, p10, p50, p90)
    return out
