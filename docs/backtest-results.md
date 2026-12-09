# Backtest results: BACKTEST (public data)

> **BACKTEST (public data).** This is not pilot data and not an Indian business. It is one French bakery's sales (Kaggle, S27, licence "© Original Authors"). The raw data is not in the repo; only aggregates appear here. Reproduce with [notebooks/01_backtest.ipynb](../notebooks/01_backtest.ipynb) or `prepwise backtest`.

## Question
**H3:** does a forecast plus the newsvendor cost model lose less money (₹) than gut feel, and than the simplest rule, "same weekday last week"?

## Setup
| | |
|---|---|
| Data | 600 open days (2 Jan 2021 – 30 Sep 2022); 30 daily-prepared items that sell on ≥ 80% of open days (drinks, coffee and the meal deal excluded) |
| Test window | 2 Apr – 30 Sep 2022 (182 days, 179 open). **5,370 item-days** per method, after 56 warm-up days |
| Procedure | Rolling origin. Each night, set tomorrow's quantity using only past data. Models are refitted weekly |
| Quantity rule | Newsvendor: the critical-ratio quantile of demand, rounded to whole units. Point forecasts get each item's recent error quantile added. LightGBM is trained directly at the quantile |
| Money | ₹ lost = waste units × (cost − salvage) + lost-sales units × (price − cost) ([costs.py](../src/prepwise/costs.py)) |

**Assumptions** (all in `BacktestConfig`; varied in the sensitivity check below)
- Unit cost = **35%** of price and leftovers are binned (salvage 0), giving a critical ratio of **0.65**. The dataset has no costs.
- €1 = **₹90**. This only scales the ₹ figures; it doesn't change the ranking.
- **Gut-feel proxy** = same weekday last week **+15%**, the midpoint of the 10–20% extra that ~75% of surveyed Mumbai owners say they make ([E01](../research/secondary-evidence.md)). This is a *mechanical* stand-in for an owner. Real owners also know about weather, events and orders, so the proxy is probably **worse** than a real owner. That makes every "vs gut feel" number an upper bound on the gain.
- **Demand = observed sales.** The data has no sell-out records. Lost sales are therefore understated for every method alike, and the censoring correction ([demand.py](../src/prepwise/demand.py)) is built and tested but not applied here. About 11% of item-days *look* like sell-outs (last sale ≥ 3 h earlier than usual on a day with typical sales). That heuristic is for context only.

## Results
₹ per item-day, lower is better. The CI is a 90% bootstrap interval over days, for the difference vs the gut-feel proxy.

| Method | ₹ lost / item-day | Waste ₹ | Lost-sales ₹ | vs gut feel | 90% CI of difference (₹) | Waste, % of demand units | WAPE | Bias |
|---|---|---|---|---|---|---|---|---|
| Gut-feel proxy (last week + 15%) | **440.0** | 225.5 | 214.5 | — | — | 27.7% | 36.5% | −0.7% |
| Same weekday last week + error quantile | 419.7 | 226.4 | 193.4 | −4.6% | [−24.9, −15.2] | 27.2% | 36.5% | −0.7% |
| Mean of last 4 same weekdays + error quantile | 440.7 | 235.5 | 205.2 | +0.2% | [−27.9, +31.0] | 28.8% | 38.4% | −2.1% |
| 7-day moving average + error quantile | 401.3 | 179.0 | 222.3 | −8.8% | [−71.8, −6.7] | 21.7% | 34.6% | −0.6% |
| **AutoETS (weekly) + error quantile** ✅ chosen | **295.1** | 152.3 | 142.8 | **−32.9%** | **[−168.6, −120.2]** | 18.2% | **25.5%** | +0.1% |
| LightGBM global quantile model | 313.1 | 145.8 | 167.3 | −28.8% | [−148.7, −106.4] | 17.4% | 26.0% | −0.8% |

**Chosen model: AutoETS.** It has the lowest ₹ lost; the selection rule is that the simplest method within 1% of the best wins. LightGBM is close but more complex and 6% worse in ₹, so it doesn't win.

**In context:** this bakery took about ₹66,500 a day across the 30 items in the test window. ₹ lost per day was about ₹13,200 under the gut-feel proxy (19.9% of revenue, of which waste at cost was 10.2%) and about ₹8,850 under AutoETS (13.3% of revenue, waste 6.9%).

### H3 kill signal: does the model beat "same weekday last week"?
Both sides use the same error-quantile rule, so this isolates the forecast.

| Method vs same weekday last week | Mean difference (₹/item-day) | 90% CI | % |
|---|---|---|---|
| **AutoETS** | **−124.6** | **[−147.9, −102.1]** | **−29.7%** |
| LightGBM | −106.7 | [−126.9, −86.4] | −25.4% |
| 7-day moving average | −18.5 | [−47.8, +10.3] | −4.4% |
| Mean of last 4 same weekdays | +21.0 | [−5.7, +46.2] | +5.0% |

**The kill signal did not fire.** The model's gain over "same weekday last week" is large and its CI excludes zero. Simple averages do *not* reliably beat last week; smoothing that also tracks weekly seasonality (ETS) does.

### Per item
AutoETS loses less than the gut-feel proxy on **30 of 30 items**, with reductions from 20% (PAIN) to 41% (BANETTINE). The biggest ₹ gain is TRADITIONAL BAGUETTE, the highest-volume item (₹3,630 → ₹2,148 per day).

### Sensitivity to the money assumptions
| Scenario | Critical ratio | Gut-feel ₹ | Best method | Best ₹ | vs gut feel | 90% CI (₹) |
|---|---|---|---|---|---|---|
| Cost 25% | 0.75 | 408.5 | AutoETS | 263.7 | −35.5% | [−170, −121] |
| **Cost 35% (base)** | 0.65 | 440.0 | AutoETS | 295.1 | −32.9% | [−169, −120] |
| Cost 50% | 0.50 | 487.1 | AutoETS | 306.8 | −37.0% | [−214, −147] |
| Cost 35%, leftovers sold at 30% of price | 0.93 | 246.7 | AutoETS | 100.9 | −59.1% | [−173, −120] |
| Gut buffer 10% | 0.65 | 434.8 | AutoETS | 295.1 | −32.1% | [−163, −116] |
| Gut buffer 20% | 0.65 | 449.3 | AutoETS | 295.1 | −34.3% | [−180, −128] |

AutoETS wins in every scenario. The gain is largest when leftovers keep some value: the critical ratio rises, the model learns to make more, and it avoids sell-outs that a flat buffer misses.

## What this does and doesn't show
- ✅ On one real bakery's sales, a forecast plus the newsvendor rule would have lost **about a third less money** than a mechanical "last week + 15%" habit. The result holds across cost assumptions and on every item.
- ✅ The H3 kill signal did not fire on backtest data.
- ⚠️ **Not an Indian outlet and not a real owner.** A real owner beats the mechanical proxy, so the real gain is smaller. By how much is unknown, and no real pilot is planned ([D1](decision-log.md)).
- ⚠️ **Censored demand.** Sales understate demand on sell-out days, for all methods.
- ⚠️ **Costs are assumed.** The ranking is stable, but the absolute ₹ figures move with the assumptions.
- ⚠️ **One bakery, one period** (Apr–Sep 2022). No festivals comparable to Indian ones are in the window.

## Decisions
1. **v1 model = AutoETS** (weekly seasonality) + per-item error quantile at the critical ratio. Keep "same weekday last week" as the cold-start rule for items with under 14 days of history.
2. **Keep LightGBM as a candidate, not the default.** Revisit when several businesses' data can train one global model.
3. **The synthetic switchback (Stage 9) will compare AutoETS against the same gut-feel proxy**, with its buffer and noise varied, so the claim stays tied to stated assumptions.

## Product numbers (for later docs; BACKTEST only)
- ₹ lost per item-day: **440 → 295 (−32.9%, 90% CI of the difference ₹ −169 to −120)**.
- Waste units as a share of demand: **27.7% → 18.2%**.
- Forecast WAPE: **36.5% → 25.5%**.
