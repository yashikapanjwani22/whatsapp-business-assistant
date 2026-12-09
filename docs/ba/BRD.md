# Business Requirements Document (BRD): Prepwise v1

| | |
|---|---|
| Version | 1.0 (draft for sign-off) · 9 Dec 2026 |
| Author / sponsor | Product owner |
| Status | Draft. Evidence base is secondary research and backtest; no real pilot business ([D1](../decision-log.md)) |
| Related | [PRD](../PRD.md) · [FRD](FRD.md) · [user stories](user-stories.md) · [metrics](../metrics.md) |

## 1. Business problem
Single-outlet bakeries, cafés and sweet shops decide tomorrow's quantities from memory plus a flat buffer ([as-is process](process-as-is.md)). Most surveyed Mumbai restaurant owners prepare 10–20% extra on purpose ([E01](../../research/secondary-evidence.md)). Leftovers of 1-day items are mostly lost, and sell-outs send customers away. Neither loss is recorded, so the owner can't see it in ₹ and can't improve.

## 2. Business objectives
| ID | Objective | Measure | Target | Evidence for the target |
|---|---|---|---|---|
| OBJ-1 | Cut money lost to waste and sell-outs | ₹ lost per item-day vs the business's own baseline | **−20%** within 4 weeks of treatment days | Backtest: −32.9% vs a mechanical gut-feel proxy ([backtest](../backtest-results.md)). Target set lower because real owners beat the proxy |
| OBJ-2 | Don't trade waste for sell-outs | Sell-out rate (item-days with a sold-out time) | Not higher than baseline (guardrail) | — |
| OBJ-3 | Keep owner effort tiny | Daily logging time (self-reported) | ≤ 2 min/day | Design constraint (synthesis T5) |
| OBJ-4 | Make losses visible | Weekly ₹ report delivered | 100% of weeks | — |
| OBJ-5 | Prove impact honestly | Pre-registered switchback analysis | Decision rule applied as written | Experiment design (Stage 8) |
| OBJ-6 | Run at ₹0 | Monthly cash cost | ₹0 | Free tiers only |

## 3. Scope
**In scope (v1):** onboarding by the product owner; a Google Sheet daily log; nightly pipeline (ingest, checks, censored demand, forecast, newsvendor quantity, experiment arm); prep list in the Sheet, by email and as a WhatsApp click-to-send message; owner web view by secret link; admin view; weekly ₹ report; feedback; a public demo on public data.

**Out of scope (v1)**, with the reasons in the [PRD](../PRD.md#scope): ingredient-level inventory and purchasing; multi-outlet chains; live POS integrations; WhatsApp Business API automation; owner self-signup; payments; GenAI features; native app; intraday replenishment (sweet shops topping up trays).

## 4. Stakeholders
See [stakeholder-map.md](stakeholder-map.md) and [RACI.md](RACI.md). Primary: owner/manager. Secondary: kitchen staff, counter staff. Operator: product owner.

## 5. Business requirements
| ID | Requirement | Objective | Priority |
|---|---|---|---|
| BR-1 | The business must get a recommended quantity per item for the next day, before prep is decided (by 06:00 IST at the latest) | OBJ-1 | Must |
| BR-2 | Recommendations must weigh the ₹ cost of waste against the ₹ cost of a sell-out for each item | OBJ-1, OBJ-2 | Must |
| BR-3 | Daily logging must take ≤ 2 minutes on a basic Android phone, with no login | OBJ-3 | Must |
| BR-4 | The owner must see waste ₹ and lost-sales ₹ each week, against their own baseline | OBJ-4 | Must |
| BR-5 | The owner stays in control: they can override any number with a reason, and no item is set to zero without their OK | OBJ-1, OBJ-2 | Must |
| BR-6 | Impact must be measured with a pre-registered switchback design, and results reported with confidence intervals | OBJ-5 | Must |
| BR-7 | Each business's data is private to it and the product owner; it can be exported or deleted on request | OBJ-6 (trust) | Must |
| BR-8 | The service must run on free tiers and recover from failures without sending a wrong or empty list | OBJ-6 | Must |
| BR-9 | A new business must go from "agreed" to a working Sheet and link in ≤ 15 minutes of operator time | OBJ-3 | Should |
| BR-10 | A public demo must show the product on public data without exposing any business's data | Portfolio | Should |

## 6. Assumptions
- A1: Owners will log daily if it takes ≤ 2 min (**H2: untestable without real owners**; stated as an input in the simulation).
- A2: Unit cost ≈ 35% of price where the owner doesn't know it. Configurable per item.
- A3: Sold-out time is a usable signal for censored demand. The intraday curve is learned from the business's data, or else the linear default.
- A4: Owners already use WhatsApp and Google Sheets on Android (synthesis T5/PP1; assumption).

## 7. Constraints
- ₹0 budget, free tiers only (Supabase, Streamlit Community Cloud, GitHub Actions, Brevo, Sheets API).
- No WhatsApp Business API (needs business verification); click-to-send links only.
- Supabase Free pauses after inactivity (the nightly job keeps it active).
- No real pilot business ([D1](../decision-log.md)). Acceptance relies on UAT by the product owner and a SYNTHETIC switchback.

## 8. Dependencies
Google Sheets API (service account) · Supabase Postgres · Brevo sender verification · GitHub Actions schedule · Streamlit Community Cloud · public dataset (S27 private backtest, S39 CC0 demo).

## 9. Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Owners stop logging | High | High | 2 fields + default values; WhatsApp reminder; POS CSV path (Next) |
| Wrong list on a festival day loses trust | Medium | High | Holiday/festival calendar; reason text; owner override |
| Kitchen ignores the list | Medium | High | Printable list, the night before, rounded to trays |
| Free-tier limits or pauses | Medium | Medium | Batch API calls; keep-alive via the nightly job; catch-up run |
| Censoring correction overestimates demand | Medium | Medium | Cap at 3×; tested; compared in analysis |
| No real users, so claims overreach | Certain | High | Labels everywhere; H2/H4/H5 reported as untested |

## 10. Success criteria (v1 acceptance)
1. All Must BRs met, as traced in the [FRD traceability matrix](FRD.md#5-traceability-matrix).
2. The nightly run for 3 businesses × 30 items finishes in < 2 min with a ≥ 99% success rate over the run period.
3. The switchback (SYNTHETIC, Stage 9) is analysed against the pre-registered rule.
4. UAT passed for every Must story ([UAT plan](UAT-plan.md), Stage 8).

## 11. Sign-off
| Role | Name | Decision | Date |
|---|---|---|---|
| Sponsor / product owner | _[FILL]_ | ☐ Approved ☐ Changes needed | |
| Business representative | *None: no pilot business ([D1](../decision-log.md)). Would be the owner of a pilot business* | — | — |
