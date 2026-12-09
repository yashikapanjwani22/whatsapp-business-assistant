# Prioritisation (RICE)

**RICE = Reach × Impact × Confidence ÷ Effort.**
- **Reach:** how many of the **first 50 target businesses** (the year-1 slice of the 3-year SOM in [market-sizing](../research/market-sizing.md)) would use the feature in a quarter. Persona mix is an ASSUMPTION: PP1 neighbourhood bakery 60% (30), PP2 sweet shop 25% (12), PP3 café/cloud kitchen 15% (8) ([personas](../research/personas.md)).
- **Impact:** 3 massive · 2 high · 1 medium · 0.5 low · 0.25 minimal, on ₹ lost or adoption.
- **Confidence:** 100% measured on real users (none exist, [D1](decision-log.md)) · **80%** backtest-tested or strong evidence · **50%** secondary evidence or reasoned assumption · **20%** guess.
- **Effort:** person-weeks.

| # | Feature | Reach | Impact | Conf. | Effort | **RICE** | Evidence behind Reach/Impact | Decision |
|---|---|---|---|---|---|---|---|---|
| 1 | Tray/batch rounding + display minimum | 50 | 0.5 | 80% | 0.25 | **80.0** | Kitchen follows trays, not decimals ([stakeholder risk](ba/stakeholder-map.md)); built and tested | MVP |
| 2 | WhatsApp click-to-send prep list | 45 | 1 | 50% | 0.5 | **45.0** | Owners run orders on WhatsApp (E08 context; A4); verbal hand-off pain ([as-is](ba/process-as-is.md) step 4) | MVP |
| 3 | Newsvendor prep list (per-item buffer) | 50 | 3 | 80% | 3 | **40.0** | Flat 10–20% buffer is the norm (E01). Backtest −32.9% ₹ lost ([results](backtest-results.md)) | MVP |
| 4 | Override with a reason | 50 | 1 | 80% | 1 | **40.0** | Owner control is a trust requirement (BR-5); overrides become learning data | MVP |
| 5 | Censored-demand correction (sold-out time) | 50 | 1 | 80% | 1 | **40.0** | ~11% of item-days look like sell-outs in the backtest data; built and tested | MVP |
| 6 | Weekly ₹ report | 50 | 2 | 50% | 1.5 | **33.3** | Waste ₹ is invisible today (T5, E07, E12) | MVP |
| 7 | Google Sheet daily log | 50 | 2 | 50% | 2 | **25.0** | No records exist (as-is step 8). H2 untested, so confidence is capped | MVP |
| 8 | Reason text per item | 50 | 1 | 50% | 1 | **25.0** | Trust and follow rate (H4); kitchen buy-in | MVP |
| 9 | Holiday/festival calendar | 50 | 1 | 50% | 1 | **25.0** | Festival spikes (PP2 assumption); holiday features in the LightGBM test | MVP |
| 10 | Hindi labels in Sheet and view | 40 | 0.5 | 50% | 0.5 | **20.0** | Counter staff are the loggers (stakeholder map) | MVP |
| 11 | Printable list | 30 | 0.5 | 50% | 0.5 | **15.0** | PP1 kitchens work from paper (assumption) | MVP |
| 12 | LightGBM global model as default | 50 | 0.25 | 80% | 1 | **10.0** | Backtest: 6% *worse* than AutoETS in ₹ | Later (when multi-business data exists) |
| 13 | Owner self-signup | 50 | 0.5 | 50% | 3 | **4.2** | Concierge onboarding is fine below 50 businesses | Later |
| 14 | POS CSV import | 8 | 2 | 50% | 2 | **4.0** | Only PP3 likely has a POS export (assumption) | Next |
| 15 | WhatsApp Business API automation | 45 | 0.5 | 50% | 4 | **2.8** | Needs business verification; click-to-send covers the job | Later |
| 16 | Weather signal | 50 | 0.5 | 20% | 2 | **2.5** | No evidence on weather sensitivity in India yet | Later |
| 17 | Intraday replenishment (sweet shops) | 12 | 2 | 50% | 6 | **2.0** | Trays swapped 4–5×/day (E03); PP2 only | Next (if sweet shops are pursued) |
| 18 | Ingredient-level purchasing | 50 | 1 | 20% | 8 | **1.3** | No evidence it's the top pain; large scope | Later |
| 19 | Multi-outlet support | 2 | 1 | 50% | 6 | **0.2** | Target is single outlets | Won't (v1) |

**Cut-off:** RICE ≥ 15 goes into the MVP. This matches the scope in the [PRD](PRD.md#scope).
**Sanity check:** the newsvendor list (the core value) scores 40, not first, because rounding and click-to-send are tiny efforts. RICE ranks *order of work*, not importance. Without #3 nothing else matters, so it is built first regardless ([sprint plan](ba/jira-setup.md#3-sprint-plan-2-week-sprints)).
