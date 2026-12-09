from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from prepwise.backtest.data import load_french_bakery
from prepwise.backtest.report import bootstrap_mean_diff, choose_method
from prepwise.backtest.run import (
    METHODS,
    BacktestConfig,
    probable_sell_out_share,
    run_backtest,
)

FAST = BacktestConfig(
    test_days=21,
    warmup_days=14,
    n_boot=200,
    gbm_params={"num_boost_round": 20, "min_data_in_leaf": 5},
)


def test_loader_stages_and_filters(bakery_csv: Path) -> None:
    data = load_french_bakery(bakery_csv)
    assert set(data.panel["item"].astype(str)) == {"CROISSANT", "BAGUETTE", "TARTELETTE"}
    assert data.quality["negative_qty_lines"] == 1
    assert data.quality["sale_lines"] > 0
    # calendar-complete panel; closed days have no sales
    assert data.panel.groupby("item", observed=True).size().nunique() == 1
    closed = ~data.panel["is_open"]
    assert closed.any() and data.panel.loc[closed, "sold_qty"].isna().all()
    assert data.prices.set_index("item").loc["TARTELETTE", "unit_price_eur"] == pytest.approx(3.5)
    assert data.slots["qty"].gt(0).all()


def test_loader_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_french_bakery(tmp_path / "nope.csv")


def test_backtest_end_to_end(bakery_csv: Path) -> None:
    data = load_french_bakery(bakery_csv)
    result = run_backtest(data, FAST)
    assert list(result.summary["method"]) == list(METHODS)
    assert result.chosen_method in METHODS
    days = result.item_days
    assert (days["date"] >= result.test_start).all()
    assert days["demand"].notna().all()
    assert (days["qty"] >= 0).all()
    np.testing.assert_allclose(days["money_lost"], days["waste_money"] + days["lost_sales_money"])
    ref = result.summary.set_index("method").loc["gut_feel"]
    assert ref["diff_vs_gut_feel"] == 0
    assert result.per_item.shape == (3, len(METHODS))

    # re-running with cached ETS forecasts and another cost assumption works
    rerun = run_backtest(data, FAST.model_copy(update={"cost_share": 0.5}), result.ets_points)
    assert rerun.config.critical_ratio == pytest.approx(0.5)


def test_config_critical_ratio() -> None:
    assert BacktestConfig().critical_ratio == pytest.approx(0.65)


def test_probable_sell_out_share(bakery_csv: Path) -> None:
    share = probable_sell_out_share(load_french_bakery(bakery_csv).panel)
    assert 0 <= share <= 1


def test_bootstrap_ci_contains_true_mean() -> None:
    rng = np.random.default_rng(0)
    a = rng.normal(10, 1, 500)
    out = bootstrap_mean_diff(a, np.zeros(500), n_boot=500, rng=rng)
    assert out.low < 10 < out.high
    assert out.low < out.mean < out.high
    with pytest.raises(ValueError):
        bootstrap_mean_diff([np.nan], [1.0])


def test_choose_method_prefers_simpler_on_ties() -> None:
    costs = pd.Series({"simple": 100.5, "fancy": 100.0, "worse": 120.0})
    assert choose_method(costs, ["simple", "fancy", "worse"]) == "simple"
    assert (
        choose_method(pd.Series({"simple": 130.0, "fancy": 100.0}), ["simple", "fancy"]) == "fancy"
    )
    with pytest.raises(ValueError):
        choose_method(costs, ["other"])
