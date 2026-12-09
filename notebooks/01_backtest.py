# ---
# jupyter:
#   jupytext:
#     formats: py:percent,ipynb
#     text_representation:
#       extension: .py
#       format_name: percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %% [markdown]
# # 01 · Backtest: does a forecast + cost model beat gut feel? (BACKTEST, public data)
#
# **BACKTEST (public data).** This is not pilot data and not an Indian business.
# Data: *French bakery daily sales* (Kaggle, uploader Matthieu Gimbert; licence "Data files ©
# Original Authors"). It is used privately: the raw file is not committed, and only aggregate
# results appear here. See `research/sources.csv` S27.
#
# **Question (H3):** does a simple forecast plus the newsvendor cost model lose less money
# than an owner's gut feel, and than "same weekday last week"?
#
# **Assumptions** (all in `BacktestConfig`; varied in the sensitivity section):
# - Unit cost = 35% of price; leftovers binned (salvage 0) → critical ratio 0.65.
# - Prices converted at ₹90 per € (only scales the ₹ figures).
# - Gut-feel proxy = same weekday last week + 15% (from evidence E01: owners prepare 10–20% extra).
# - **Demand = observed sales.** The data has no sell-out records, so lost sales are
#   understated for every method alike.
#
# **Method:** rolling origin. Every night a quantity is set for the next day using only past
# data. Models are refitted weekly. The test window is the last 182 days, after 56 warm-up days
# used to learn each item's forecast errors.

# %%
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from prepwise.backtest.data import load_french_bakery
from prepwise.backtest.report import bootstrap_mean_diff
from prepwise.backtest.run import (
    METHOD_LABELS,
    METHODS,
    BacktestConfig,
    probable_sell_out_share,
    run_backtest,
)
from prepwise.demand import profile_from_sales

pd.set_option("display.width", 200)
pd.set_option("display.precision", 1)
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
CSV = ROOT / "data" / "raw" / "french_bakery" / "Bakery sales.csv"
IMG = ROOT / "docs" / "img"
IMG.mkdir(parents=True, exist_ok=True)
TAG = "BACKTEST (public data)"

# %% [markdown]
# ## 1. Data and data quality

# %%
data = load_french_bakery(CSV)
panel = data.panel
summary_dq = pd.Series(
    {
        **data.quality,
        "items_in_scope": panel["item"].nunique(),
        "calendar_days": panel["date"].nunique(),
        "first_day": panel["date"].min().date(),
        "last_day": panel["date"].max().date(),
    }
)
summary_dq

# %% [markdown]
# Negative quantities are returns or corrections and are netted within each day. Items in scope
# are the 30 prepared daily (drinks, coffee and the meal deal are excluded) that sell on at
# least 80% of open days.

# %% [markdown]
# ## 2. Intraday sales curve (used to correct for sell-outs)
# F(t) = share of a normal day's units sold by time t. If an item sells out at t, demand ≈ sales / F(t).

# %%
pooled = data.slots.groupby("slot_minute", as_index=False)["qty"].sum()
profile = profile_from_sales(pooled["slot_minute"], pooled["qty"], slot_minutes=30)
checkpoints = {f"{h:02d}:00": float(profile.share_by(h * 60)) for h in (10, 12, 14, 17)}
print({k: f"{v:.0%}" for k, v in checkpoints.items()})

fig, ax = plt.subplots(figsize=(7, 3.5))
ax.plot(profile.minutes / 60, profile.cumulative_share, color="#2f6f4f")
ax.set_xlabel("time of day (hour)")
ax.set_ylabel("share of day's units sold")
ax.set_title(f"Cumulative intraday sales, all items · {TAG}")
ax.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(IMG / "backtest_intraday_curve.png", dpi=120)

# %%
sellout_share = probable_sell_out_share(panel)
print(f"Item-days that look like a sell-out (heuristic, context only): {sellout_share:.1%}")

# %% [markdown]
# ## 3. Backtest

# %%
result = run_backtest(data, BacktestConfig())
print(f"Test window: {result.test_start.date()} → {result.test_end.date()}")
print(f"Item-days scored per method: {len(result.item_days) // len(METHODS)}")
table = result.summary.set_index("method")[
    [
        "money_lost_per_item_day",
        "waste_money_per_item_day",
        "lost_sales_money_per_item_day",
        "pct_change_vs_gut_feel",
        "diff_ci90_low",
        "diff_ci90_high",
        "waste_units_pct_of_demand",
        "sell_out_item_day_pct",
        "wape_pct",
        "bias_pct",
    ]
]
table

# %%
print("Chosen by ₹ lost (simplest wins ties within 1%):", result.chosen_method)

# %%
plot = result.summary.set_index("method").loc[list(METHODS)]
fig, ax = plt.subplots(figsize=(8, 4))
y = np.arange(len(plot))
ax.barh(y, plot["waste_money_per_item_day"], color="#b5651d", label="waste ₹")
ax.barh(
    y,
    plot["lost_sales_money_per_item_day"],
    left=plot["waste_money_per_item_day"],
    color="#5b8db8",
    label="lost-sales ₹",
)
ax.set_yticks(y, [METHOD_LABELS[m] for m in plot.index])
ax.invert_yaxis()
ax.set_xlabel("₹ lost per item-day (lower is better)")
ax.set_title(f"₹ lost by method · {TAG}")
ax.legend(loc="lower right")
fig.tight_layout()
fig.savefig(IMG / "backtest_money_lost_by_method.png", dpi=120)

# %% [markdown]
# ## 4. H3 kill signal: does the best model beat "same weekday last week"?
# This comparison uses the same error-quantile rule on both sides, so it isolates the forecast.

# %%
daily = result.item_days.pivot_table(
    index="date", columns="method", values="money_lost", aggfunc="mean"
)
rng = np.random.default_rng(7)
h3_rows = {
    m: bootstrap_mean_diff(daily[m], daily["same_weekday"], n_boot=2000, rng=rng)
    for m in ("ets", "lightgbm", "ma_7", "mean_4_weekdays")
}
h3 = pd.DataFrame(h3_rows, index=["mean_diff", "ci90_low", "ci90_high"]).T
h3["pct_vs_same_weekday"] = (
    100
    * h3["mean_diff"]
    / result.summary.set_index("method").loc["same_weekday", "money_lost_per_item_day"]
)
h3

# %% [markdown]
# ## 5. Per item: how many items does the chosen method improve?

# %%
per_item = result.per_item
chosen = result.chosen_method
better = (per_item[chosen] < per_item["gut_feel"]).sum()
print(f"{chosen} loses less than the gut-feel proxy on {better} of {len(per_item)} items")
(
    per_item[[chosen, "gut_feel"]]
    .assign(change_pct=lambda d: 100 * (d[chosen] / d["gut_feel"] - 1))
    .sort_values("change_pct")
)

# %% [markdown]
# ## 6. Sensitivity to the money assumptions
# Cost share changes the critical ratio, so the quantities change. ETS forecasts are reused
# (they don't depend on cost), and LightGBM is retrained at each new quantile.

# %%
scenarios = {
    "cost 25%": {"cost_share": 0.25},
    "cost 35% (base)": {},
    "cost 50%": {"cost_share": 0.50},
    "cost 35%, salvage 30% of price": {"salvage_share": 0.30},
    "gut buffer 10%": {"gut_buffer": 0.10},
    "gut buffer 20%": {"gut_buffer": 0.20},
}
rows = []
for name, change in scenarios.items():
    cfg = BacktestConfig().model_copy(update=change)
    res = run_backtest(data, cfg, ets_points=result.ets_points)
    s = res.summary.set_index("method")
    rows.append(
        {
            "scenario": name,
            "critical_ratio": cfg.critical_ratio,
            "gut_feel_₹": s.loc["gut_feel", "money_lost_per_item_day"],
            "best_method": res.chosen_method,
            "best_₹": s.loc[res.chosen_method, "money_lost_per_item_day"],
            "best_vs_gut_pct": s.loc[res.chosen_method, "pct_change_vs_gut_feel"],
            "best_ci90": f"[{s.loc[res.chosen_method, 'diff_ci90_low']:.0f}, "
            f"{s.loc[res.chosen_method, 'diff_ci90_high']:.0f}]",
        }
    )
sensitivity = pd.DataFrame(rows).set_index("scenario")
sensitivity

# %% [markdown]
# ## 7. Save aggregate results (no raw rows)

# %%
out = ROOT / "data" / "warehouse" / "backtest"
out.mkdir(parents=True, exist_ok=True)
result.summary.to_csv(out / "summary.csv", index=False)
sensitivity.to_csv(out / "sensitivity.csv")
h3.to_csv(out / "h3_vs_same_weekday.csv")
print("saved to", out.relative_to(ROOT))
