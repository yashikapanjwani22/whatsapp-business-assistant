# Experiment design: SYNTHETIC switchback (pre-registration)

> **SYNTHETIC.** There are no real pilot businesses ([D1](decision-log.md)). This is the brief's Section 8 fallback: simulated owners on public bakery data, run through the real Prepwise pipeline. It tests the **model and the product loop against a mechanical gut-feel owner**. It is not a pilot with real businesses and will never be called one.

**Status:** pre-registered. This file is committed **before any switchback day is simulated**. `pipeline_runs.started_at` for every switchback run will be later than this file's commit. After that commit, only the "Deviations" section at the end may change, and every change is dated.

## 1. Question
Does Prepwise's list (AutoETS + newsvendor quantity, D5) reduce **₹ lost per item-day** compared with the owner's own gut feel, without more sell-outs? This is H3 ([hypotheses.md](hypotheses.md)), tested in the switchback design the real pilot would use.

## 2. Units, arms and assignment
- **Unit:** business-day; analysed at item-day level.
- **Arms:** *control* = the owner preps as usual; Prepwise still computes the list silently and the Sheet hides it. *Treatment* = the Sheet and owner view say "use Prepwise numbers" and show the list.
- **Assignment:** a day-level switchback, generated in advance by `plan_calendar` (seeded). Over 4 whole weeks, each weekday gets exactly 2 treatment and 2 control days per business. Seeds: SYN-FR-A **8101**, SYN-FR-B **8102**, SYN-UK **8103**. The calendars are written to `experiment_assignments` by `prepwise synthetic-setup` before the baseline starts.
- **Phases (simulated dates):** baseline Mon 26 Oct – Sun 8 Nov 2026 (14 days: logging only, no list shown) → switchback Mon 9 Nov – Sun 6 Dec 2026 (28 days; 14 treatment days per business, 12 for SYN-FR-B, which is closed on Wednesdays).

## 3. The SYNTHETIC businesses

| Code | Data (public) | Window replayed | Items | ₹ economics |
|---|---|---|---|---|
| SYN-FR-A | French bakery, S27 | Mon 4 Oct – Sun 14 Nov 2021 | 12 | median € price × 90, cost 35%, salvage 0, batch 1 |
| SYN-FR-B | Same French bakery, S27 | Mon 10 Jan – Sun 20 Feb 2022 (closed Wednesdays) | 12 | same rule |
| SYN-UK | Bread Basket, Edinburgh, S39 (CC0) | Mon 9 Jan – Sun 19 Feb 2017 | 7 | the demo's illustrative ₹ prices and tray sizes |

- **Item rule (French):** in the 8 weeks before the window, items sold on ≥ 90% of open days, the bread-slicing service excluded, top 12 by units.
- **Not independent:** SYN-FR-A and SYN-FR-B are the same shop in two seasons. Effectively there are **two shops**.
- **Demand** = the dataset's units sold that day. Those sales were themselves capped by what the shop made, so true demand on its sell-out days is understated. This is the same for both arms.
- **Prices and costs are assumptions** (as in the backtest). Neither window overlaps the backtest's test window (2 Apr – 30 Sep 2022).

## 4. The simulated owner (`prepwise.synthetic.OwnerModel`)
Fixed before the run (primary specification):

| Parameter | Value | Source |
|---|---|---|
| Gut feel | units sold on the same weekday last week, as logged (Made − Left), × (1 + buffer) × noise, rounded up to the tray | the backtest's proxy; E01 |
| Buffer | **15%** | E01: ~75% of 63 Mumbai owners prepare 10–20% extra |
| Noise | lognormal, σ = **0.10** | assumption |
| Follows the list on a treatment day | **85%** of treatment days (the whole day) | assumption; H4 can't be tested |
| Typos | **1%** of rows logged with Left > Made, rejected that night and corrected the next day | assumption |
| Sell-out time | the time of the Made-th sale that day | dataset timestamps |

All randomness is keyed by (business, date, item), so the replay is exactly reproducible. The owner can't see unmet demand, so gut feel learns from sales, as a real owner would.

## 5. Mechanics
`prepwise synthetic-replay` plays one simulated day at a time. At 22:30 the evening before, the **real** nightly pipeline (`run_pipeline`, `synthetic=True`) reads the owner's Sheet, runs the data-quality checks, ingests the logs, estimates censored demand, forecasts, and writes the next day's rows and banner back. The next day, the owner reads their Sheet, preps, and logs at closing.

The Sheet is kept in memory (saved as JSON in the git-ignored `data/pilots/synthetic/`). Rows are stored with `source = 'synthetic'` and `is_synthetic = true` on businesses flagged `is_synthetic` (migration 0007). The real nightly run never serves them, and they get no weekly report or email.

## 6. Metrics
Definitions and SQL: [metrics.md](metrics.md). All read from `core_item_day where is_synthetic`, switchback days only, active items.
- **Primary:** ₹ lost per item-day = waste ₹ + lost-sales ₹, with Prepwise's own measurement rule. Lost sales come from the censored-demand estimate, which is what Prepwise would see in a real shop.
- **Guardrail:** sell-out rate (share of item-days with a sell-out time).
- **Secondary:** waste ₹ and lost-sales ₹ separately; waste units; sell-out time; follow rate; data-quality failures per 100 rows.
- **Oracle check (secondary):** ₹ lost using the dataset's true units sold instead of the censored estimate. This shows whether the measurement rule flatters either arm.

## 7. Analysis plan (run in Stage 10, `notebooks/02_experiment`)
1. **Intent-to-treat (primary):** difference in mean ₹ lost per item-day, treatment − control, pooled over the three businesses.
   - **90% CI:** bootstrap with business-days as the resampling unit (resampled within business and arm, 5,000 resamples, seed 20261209).
2. **Regression (robustness):** `money_lost ~ treatment + C(item) + C(weekday) + C(business)`, standard errors clustered by business-day. Three businesses are too few clusters, so there is no business-level clustering; this is stated, not hidden.
3. **Followed days (secondary, per-protocol):** treatment item-days where Made is within ±10% of the list, against control. Biased by construction, so it never decides anything.
4. **Per business:** the same ITT difference for each business, to show whether one shop drives the result.
5. **Novelty and carryover:** the ITT difference in switchback weeks 1–2 vs 3–4. Carryover is ruled out by design: leftovers are not sold the next day, and simulated demand doesn't depend on the arm.
6. **Sensitivity (reported, not used for the decision):**
   - buffer 0% and 30%;
   - noise σ 0.20;
   - follow rate 60% and 100%.
   Each is replayed in a throwaway database schema (like the tests), so the primary data is never touched.

## 8. Precision (what this can detect)
From `prepwise synthetic-precision`, which uses gut feel only, with no Prepwise involved:
- **80 business-days.** ₹ lost per item-day averages **₹459**, with a within-business SD of **₹314**.
- **Minimum detectable effect:** about **₹175 per item-day (≈ 38%)**, at 90% two-sided and 80% power, with half the business-days in each arm.

The backtest's gain was about 33% (−₹145). So a true effect of that size could easily be missed: **this run is underpowered and is a pilot study, not a powered test.** A null result would say "not shown", not "no effect".

## 9. Decision rule (pre-registered)
- **Continue (adopt the list as the default):** ITT ₹ lost per item-day is lower in treatment, with the 90% CI's upper bound below 0, **and** the sell-out rate difference's 90% CI upper bound is at most **+5 percentage points**.
- **Iterate on the quantity rule (e.g. the critical ratio):** ₹ lost falls, but the sell-out rate rises beyond that bound.
- **Not shown:** the ₹ CI includes 0. With this run's precision, that is the expected outcome for effects under about 38%. Report it as not shown, not as "no effect".
- **Stop:** ₹ lost is higher in treatment, with the CI's lower bound above 0.

H3's verdict will quote the decision word above and the CI, labelled SYNTHETIC. It is never described as statistically proven.

## 10. What this cannot tell us
- How real owners log, follow or override (H2, H4).
- Whether owners trust the list.
- Effects in Indian shops: the demand is European, so Indian festivals don't move it.
- Whether the ₹ assumptions hold.

The simulated owner is a mechanical rule, so a gain here is an upper-bound-style signal about the model, not about adoption.

## Deviations
*None yet. Any change after the switchback starts is dated and explained here.*
