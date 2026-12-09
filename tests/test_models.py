import numpy as np
import pandas as pd
import pytest

from prepwise.models.baselines import (
    gut_feel,
    mean_last_4_weekdays,
    moving_average_7,
    same_weekday_last_week,
    validate_panel,
)
from prepwise.models.ets import ets_forecasts
from prepwise.models.gbm import FEATURES, build_features, gbm_forecasts
from prepwise.models.quantiles import residual_quantile_offset


def _row(panel: pd.DataFrame, item: str, day_index: int) -> int:
    dates = panel["date"].drop_duplicates().sort_values().reset_index(drop=True)
    return int(panel.index[(panel["item"] == item) & (panel["date"] == dates[day_index])][0])


def test_validate_panel(small_panel: pd.DataFrame) -> None:
    validate_panel(small_panel)
    with pytest.raises(ValueError, match="missing"):
        validate_panel(small_panel.drop(columns="demand"))
    with pytest.raises(ValueError, match="sorted"):
        validate_panel(small_panel.drop(index=5))


def test_same_weekday_uses_last_week_or_two_weeks_back(small_panel: pd.DataFrame) -> None:
    fc = same_weekday_last_week(small_panel)
    assert fc[_row(small_panel, "A", 14)] == small_panel.loc[_row(small_panel, "A", 7), "demand"]
    # day 23's last-week twin (day 16) is closed → use day 9
    assert fc[_row(small_panel, "A", 23)] == small_panel.loc[_row(small_panel, "A", 9), "demand"]
    # never leaks across items or into the first week
    assert np.isnan(fc[_row(small_panel, "B", 3)])


def test_baselines_recover_a_pure_weekly_pattern(small_panel: pd.DataFrame) -> None:
    late = small_panel["date"] >= small_panel["date"].min() + pd.Timedelta(days=35)
    open_ = small_panel["demand"].notna()
    for fc in (same_weekday_last_week(small_panel), mean_last_4_weekdays(small_panel)):
        np.testing.assert_allclose(fc[late & open_], small_panel.loc[late & open_, "demand"])
    ma = moving_average_7(small_panel)
    assert ma[late].notna().all()
    assert np.isnan(ma[_row(small_panel, "A", 0)])


def test_gut_feel_adds_buffer(small_panel: pd.DataFrame) -> None:
    np.testing.assert_allclose(
        gut_feel(small_panel, 0.2).dropna(), (same_weekday_last_week(small_panel) * 1.2).dropna()
    )
    with pytest.raises(ValueError):
        gut_feel(small_panel, -0.1)


def test_residual_quantile_uses_only_past_errors(small_panel: pd.DataFrame) -> None:
    point = pd.Series(small_panel["demand"].fillna(0) - 2.0, index=small_panel.index)
    offset = residual_quantile_offset(small_panel, point, q=0.65, window=14, min_periods=3)
    assert offset[_row(small_panel, "A", 0)] == 0.0  # no history yet
    assert offset[_row(small_panel, "A", 20)] == pytest.approx(2.0)
    with pytest.raises(ValueError):
        residual_quantile_offset(small_panel, point, q=1.0)


def test_build_features_has_no_same_day_leak(small_panel: pd.DataFrame) -> None:
    feats = build_features(small_panel, [pd.Timestamp("2022-01-10")])
    assert list(feats.columns) == FEATURES
    row = _row(small_panel, "A", 7)  # 2022-01-10
    assert feats.loc[row, "is_holiday"] == 1
    assert feats.loc[_row(small_panel, "A", 6), "is_day_before_holiday"] == 1
    assert feats.loc[row, "lag_7"] == small_panel.loc[_row(small_panel, "A", 0), "demand"]


def test_gbm_forecasts_shape_and_quantile_order(small_panel: pd.DataFrame) -> None:
    first = small_panel["date"].min() + pd.Timedelta(days=42)
    out = gbm_forecasts(
        small_panel,
        [],
        first,
        alpha=0.8,
        params={"num_boost_round": 30, "min_data_in_leaf": 5},
    )
    target = small_panel["date"] >= first
    assert out.loc[target, "gbm_point"].notna().all()
    assert out.loc[~target, "gbm_point"].isna().all()
    assert (out["gbm_point"].dropna() >= 0).all()
    with pytest.raises(ValueError):
        gbm_forecasts(small_panel, [], first, alpha=1.5)


def test_ets_forecasts_follow_weekly_pattern(small_panel: pd.DataFrame) -> None:
    first = small_panel["date"].max() - pd.Timedelta(days=6)
    fc = ets_forecasts(small_panel, first, refit_every=7)
    target = (small_panel["date"] >= first) & small_panel["demand"].notna()
    assert fc[small_panel["date"] < first].isna().all()
    np.testing.assert_allclose(fc[target], small_panel.loc[target, "demand"], atol=1.5)
    with pytest.raises(ValueError):
        ets_forecasts(small_panel, small_panel["date"].max() + pd.Timedelta(days=2))
