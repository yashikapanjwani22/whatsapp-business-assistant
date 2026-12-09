"""Global LightGBM model across items: a point model and a direct quantile model.

The quantile model is trained at the critical ratio, so its output *is* the newsvendor
quantity before rounding. Models are retrained every ``refit_every`` days; features for
each target day only use data up to the day before.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import lightgbm as lgb
import pandas as pd

from prepwise.models.baselines import mean_last_4_weekdays, moving_average_7

FEATURES = [
    "item",
    "weekday",
    "month",
    "is_holiday",
    "is_day_before_holiday",
    "lag_7",
    "lag_14",
    "lag_21",
    "lag_28",
    "mean_4_weekdays",
    "ma_7",
    "ma_28",
]

DEFAULT_PARAMS: dict[str, Any] = {
    "num_boost_round": 300,
    "learning_rate": 0.05,
    "num_leaves": 15,
    "min_data_in_leaf": 20,
    "bagging_fraction": 0.9,
    "bagging_freq": 1,
    "feature_fraction": 0.9,
    "seed": 7,
    "num_threads": 1,
    "verbose": -1,
}


def _fit(x: pd.DataFrame, y: pd.Series, params: dict[str, Any]) -> lgb.Booster:
    train_params = dict(params)
    rounds = int(train_params.pop("num_boost_round"))
    dataset = lgb.Dataset(x, label=y, categorical_feature=["item"], free_raw_data=True)
    return lgb.train(train_params, dataset, num_boost_round=rounds)


def build_features(panel: pd.DataFrame, holiday_dates: Iterable[pd.Timestamp]) -> pd.DataFrame:
    holidays = pd.DatetimeIndex(list(holiday_dates))
    by_item = panel.groupby("item", observed=True, sort=False)["demand"]
    previous = by_item.shift(1)
    ma_28 = (
        previous.groupby(panel["item"], observed=True, sort=False)
        .rolling(28, min_periods=7)
        .mean()
        .reset_index(level=0, drop=True)
        .reindex(panel.index)
    )
    feats = pd.DataFrame(
        {
            "item": panel["item"],
            "weekday": panel["date"].dt.dayofweek,
            "month": panel["date"].dt.month,
            "is_holiday": panel["date"].isin(holidays).astype(int),
            "is_day_before_holiday": (panel["date"] + pd.Timedelta(days=1))
            .isin(holidays)
            .astype(int),
            "lag_7": by_item.shift(7),
            "lag_14": by_item.shift(14),
            "lag_21": by_item.shift(21),
            "lag_28": by_item.shift(28),
            "mean_4_weekdays": mean_last_4_weekdays(panel),
            "ma_7": moving_average_7(panel),
            "ma_28": ma_28,
        },
        index=panel.index,
    )
    return feats[FEATURES]


def gbm_forecasts(
    panel: pd.DataFrame,
    holiday_dates: Iterable[pd.Timestamp],
    first_target: pd.Timestamp,
    alpha: float,
    refit_every: int = 7,
    params: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """Rolling next-day forecasts: columns ``gbm_point`` and ``gbm_quantile`` (NaN outside)."""
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1")
    model_params = {**DEFAULT_PARAMS, **(params or {})}
    feats = build_features(panel, holiday_dates)
    out = pd.DataFrame(index=panel.index, columns=["gbm_point", "gbm_quantile"], dtype=float)
    has_history = feats["lag_28"].notna()
    is_open = panel["demand"].notna()
    last = panel["date"].max()

    for cutoff in pd.date_range(first_target, last, freq=f"{refit_every}D"):
        train = (panel["date"] < cutoff) & is_open & has_history
        target = (panel["date"] >= cutoff) & (
            panel["date"] < cutoff + pd.Timedelta(days=refit_every)
        )
        if not train.any() or not target.any():
            continue
        x_train, y_train = feats.loc[train], panel.loc[train, "demand"]
        point = _fit(x_train, y_train, {**model_params, "objective": "regression"})
        quant = _fit(x_train, y_train, {**model_params, "objective": "quantile", "alpha": alpha})
        x_target = feats.loc[target]
        out.loc[target, "gbm_point"] = point.predict(x_target)
        out.loc[target, "gbm_quantile"] = quant.predict(x_target)

    return out.clip(lower=0.0)
