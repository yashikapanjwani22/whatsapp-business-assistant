"""Rolling-origin backtest: every method's next-day quantity, scored in ₹ lost.

All outputs are BACKTEST (public data). Costs are not in the dataset, so unit cost and
salvage value are stated assumptions (``BacktestConfig``); prices are converted to ₹ at a
stated rate. Observed sales stand in for demand (the data has no sell-out records).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import holidays as holidays_lib
import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from prepwise.backtest.data import BakeryData
from prepwise.backtest.report import bootstrap_mean_diff, choose_method
from prepwise.costs import critical_ratio, money_lost
from prepwise.models.baselines import (
    gut_feel,
    mean_last_4_weekdays,
    moving_average_7,
    same_weekday_last_week,
    validate_panel,
)
from prepwise.models.ets import ets_forecasts
from prepwise.models.gbm import gbm_forecasts
from prepwise.models.quantiles import residual_quantile_offset
from prepwise.newsvendor import round_to_batch

# Ordered simplest first: ties go to the simpler method.
METHODS = ("gut_feel", "same_weekday", "mean_4_weekdays", "ma_7", "ets", "lightgbm")
METHOD_LABELS = {
    "gut_feel": "Owner gut-feel proxy (last week + 15%)",
    "same_weekday": "Same weekday last week + error quantile",
    "mean_4_weekdays": "Mean of last 4 same weekdays + error quantile",
    "ma_7": "7-day moving average + error quantile",
    "ets": "AutoETS (weekly) + error quantile",
    "lightgbm": "LightGBM global quantile model",
}
REFERENCE = "gut_feel"


class BacktestConfig(BaseModel):
    """Assumptions and settings. Every money assumption is named here and nowhere else."""

    model_config = ConfigDict(frozen=True)

    test_days: int = Field(default=182, ge=7)
    warmup_days: int = Field(default=56, ge=14)
    cost_share: float = Field(default=0.35, gt=0, lt=1)  # ASSUMPTION: unit cost = 35% of price
    salvage_share: float = Field(default=0.0, ge=0, lt=1)  # ASSUMPTION: leftovers are binned
    eur_to_inr: float = Field(default=90.0, gt=0)  # ASSUMPTION: stated conversion rate
    gut_buffer: float = Field(default=0.15, ge=0)  # ASSUMPTION from evidence E01 (10-20%)
    refit_every: int = Field(default=7, ge=1)
    holiday_country: str = "FR"
    gbm_params: dict[str, Any] = Field(default_factory=dict)
    n_boot: int = Field(default=2000, ge=100)
    seed: int = 7

    @property
    def critical_ratio(self) -> float:
        return float(critical_ratio(1.0, self.cost_share, self.salvage_share))


@dataclass(frozen=True)
class BacktestResult:
    item_days: pd.DataFrame  # long: one row per item-day-method in the test window
    summary: pd.DataFrame  # one row per method
    per_item: pd.DataFrame  # ₹ lost per item-day by item and method
    chosen_method: str
    test_start: pd.Timestamp
    test_end: pd.Timestamp
    config: BacktestConfig
    ets_points: pd.Series  # cost-independent; pass back in to re-run with other cost assumptions


def _holiday_dates(country: str, years: list[int]) -> list[pd.Timestamp]:
    calendar = holidays_lib.country_holidays(country, years=years)
    return [pd.Timestamp(d) for d in calendar]


def _forecasts(
    panel: pd.DataFrame,
    cfg: BacktestConfig,
    first_target: pd.Timestamp,
    ets_points: pd.Series | None,
) -> pd.DataFrame:
    cr = cfg.critical_ratio
    if ets_points is None:
        ets_points = ets_forecasts(panel, first_target, refit_every=cfg.refit_every)
    points = pd.DataFrame(
        {
            "same_weekday": same_weekday_last_week(panel),
            "mean_4_weekdays": mean_last_4_weekdays(panel),
            "ma_7": moving_average_7(panel),
            "ets": ets_points,
        },
        index=panel.index,
    )
    years = sorted(panel["date"].dt.year.unique().tolist())
    gbm = gbm_forecasts(
        panel,
        _holiday_dates(cfg.holiday_country, years),
        first_target,
        alpha=cr,
        refit_every=cfg.refit_every,
        params=cfg.gbm_params,
    )
    points["lightgbm"] = gbm["gbm_point"]

    quantities = pd.DataFrame(index=panel.index)
    quantities["gut_feel"] = gut_feel(panel, cfg.gut_buffer)
    for method in ("same_weekday", "mean_4_weekdays", "ma_7", "ets"):
        quantities[method] = points[method] + residual_quantile_offset(panel, points[method], cr)
    quantities["lightgbm"] = gbm["gbm_quantile"]
    points["gut_feel"] = points["same_weekday"]
    return points.join(quantities, lsuffix="_point", rsuffix="_qty")


def run_backtest(
    data: BakeryData,
    cfg: BacktestConfig | None = None,
    ets_points: pd.Series | None = None,
) -> BacktestResult:
    """Run every method over the test window. ``ets_points`` from an earlier result with the
    same window settings skips the slow AutoETS step (used for cost-assumption sensitivity)."""
    cfg = cfg or BacktestConfig()
    panel = data.panel.copy()
    panel["demand"] = panel["sold_qty"].astype(float)
    validate_panel(panel)

    test_end = panel["date"].max()
    test_start = test_end - pd.Timedelta(days=cfg.test_days - 1)
    first_target = test_start - pd.Timedelta(days=cfg.warmup_days)
    fc = _forecasts(panel, cfg, first_target, ets_points)

    prices = data.prices.set_index("item")["unit_price_eur"] * cfg.eur_to_inr
    price = panel["item"].astype(str).map(prices).astype(float)
    in_test = (panel["date"] >= test_start) & panel["demand"].notna()

    frames = []
    for method in METHODS:
        qty = round_to_batch(fc[f"{method}_qty"])
        loss = money_lost(
            made=qty,
            demand=panel["demand"].fillna(0.0),
            unit_price=price,
            unit_cost=price * cfg.cost_share,
            salvage_value=price * cfg.salvage_share,
        )
        frames.append(
            pd.DataFrame(
                {
                    "item": panel["item"].astype(str),
                    "date": panel["date"],
                    "method": method,
                    "demand": panel["demand"],
                    "point": fc[f"{method}_point"],
                    "qty": qty,
                    "waste_units": loss.waste_units,
                    "lost_units": loss.lost_units,
                    "waste_money": loss.waste_money,
                    "lost_sales_money": loss.lost_sales_money,
                    "money_lost": loss.total_money,
                }
            )[in_test.to_numpy()]
        )
    item_days = pd.concat(frames, ignore_index=True)
    complete = item_days.groupby(["item", "date"])["point"].transform(lambda s: s.notna().all())
    item_days = item_days[complete].reset_index(drop=True)

    summary = summarise(item_days, cfg)
    per_item = item_days.pivot_table(
        index="item", columns="method", values="money_lost", aggfunc="mean"
    )[list(METHODS)]
    chosen = choose_method(summary.set_index("method")["money_lost_per_item_day"], METHODS)
    return BacktestResult(
        item_days=item_days,
        summary=summary,
        per_item=per_item,
        chosen_method=chosen,
        test_start=test_start,
        test_end=test_end,
        config=cfg,
        ets_points=fc["ets_point"],
    )


def summarise(item_days: pd.DataFrame, cfg: BacktestConfig) -> pd.DataFrame:
    g = item_days.groupby("method", sort=False)
    demand_total = g["demand"].sum()
    abs_err = (item_days["point"] - item_days["demand"]).abs().groupby(item_days["method"]).sum()
    err = (item_days["point"] - item_days["demand"]).groupby(item_days["method"]).sum()
    summary = pd.DataFrame(
        {
            "label": [METHOD_LABELS[m] for m in g.groups],
            "money_lost_per_item_day": g["money_lost"].mean(),
            "waste_money_per_item_day": g["waste_money"].mean(),
            "lost_sales_money_per_item_day": g["lost_sales_money"].mean(),
            "waste_units_pct_of_demand": 100 * g["waste_units"].sum() / demand_total,
            "sell_out_item_day_pct": 100 * g["lost_units"].apply(lambda s: (s > 0).mean()),
            "wape_pct": 100 * abs_err / demand_total,
            "bias_pct": 100 * err / demand_total,
        }
    )
    summary.index.name = "method"
    summary = summary.reindex(list(METHODS)).reset_index()

    daily = item_days.pivot_table(
        index="date", columns="method", values="money_lost", aggfunc="mean"
    )
    ref = daily[REFERENCE].to_numpy()
    rng = np.random.default_rng(cfg.seed)
    ci_rows = [
        bootstrap_mean_diff(daily[m].to_numpy(), ref, n_boot=cfg.n_boot, rng=rng) for m in METHODS
    ]
    summary["diff_vs_gut_feel"] = [r.mean for r in ci_rows]
    summary["diff_ci90_low"] = [r.low for r in ci_rows]
    summary["diff_ci90_high"] = [r.high for r in ci_rows]
    ref_mean = summary.loc[summary["method"] == REFERENCE, "money_lost_per_item_day"].iloc[0]
    summary["pct_change_vs_gut_feel"] = 100 * summary["diff_vs_gut_feel"] / ref_mean
    return summary


def probable_sell_out_share(panel: pd.DataFrame, hours_early: float = 3.0) -> float:
    """Share of open item-days that *look* like a sell-out: the last sale came much earlier
    than usual on a day with at least typical sales. A heuristic for context only; the
    dataset has no sell-out records, so the backtest does not adjust demand with it.
    """
    open_days = panel[panel["sold_qty"].notna() & panel["last_sale_minute"].notna()]
    by_item = open_days.groupby("item", observed=True)
    usual_last = by_item["last_sale_minute"].transform("median")
    usual_qty = by_item["sold_qty"].transform("median")
    early = open_days["last_sale_minute"] < usual_last - hours_early * 60
    busy = open_days["sold_qty"] >= usual_qty
    return float((early & busy).mean())
