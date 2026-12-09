# PRD: Prepwise v1

| | |
|---|---|
| Owner | Product owner · 9 Dec 2026 · v1.0 |
| Status | Approved for build (Stages 5–7) |
| Evidence base | Secondary research (13 findings), backtest on one public bakery dataset. **No real users** ([D1](decision-log.md)) |
| Related | [BRD](ba/BRD.md) · [FRD](ba/FRD.md) · [user stories](ba/user-stories.md) · [RICE](prioritization.md) · [metrics](metrics.md) · [wireframes](wireframes.md) |

## 1. Problem
A single-outlet bakery or café decides tomorrow's quantity of each item from memory plus one flat "make a bit extra" buffer. Leftover 1-day items are mostly lost, and sell-outs turn customers away. Neither shows up anywhere in rupees, so the owner can't tell whether planning is getting better.

## 2. Evidence
| Claim | Evidence | Strength |
|---|---|---|
| Over-prep is deliberate and common | ~75% of 63 Mumbai restaurant owners prepare 10–20% extra (E01); small outlets over-prepare (E02) | High / Med |
| Leftovers lose value | Bread often binned rather than discounted (E10); few formal leftover policies (E01) | Low / High |
| Shelf life is short | Milk sweets ~2–3 days (E04) | High |
| Nobody measures it | India has no representative food-waste studies (E12) | Med |
| A per-item cost model helps | Backtest: ₹ lost per item-day 440 → 295 (−32.9%, 90% CI ₹ −169 to −120) vs a gut-feel proxy, and −29.7% vs same-weekday-last-week ([results](backtest-results.md)) | BACKTEST (public data) |

Full log: [secondary-evidence.md](../research/secondary-evidence.md) (13 findings, 39 sources). Synthesis verdict: **ADJUST** ([synthesis](../research/synthesis.md)).

## 3. Users
- **Primary:** PP1 "the neighbourhood baker": single outlet, 15–25 daily items, Android + WhatsApp, no POS.
- **Secondary:** PP2 mithai shop (partial fit: intraday top-ups are out of v1); PP3 café/cloud kitchen (good data fit).
- **Not for:** PP-X, the made-to-order home baker.
All are **proto-personas** ([personas.md](../research/personas.md)).

**Jobs to be done:** (1) know tomorrow's quantity per item at closing; (2) make more of the *right* items on busy days; (3) see in ₹ what leftovers and sell-outs cost each week.

## 4. Goals and non-goals
**Goals**
- G1: Reduce ₹ lost per item-day by ≥ 20% vs the business's own baseline (North Star; [metrics](metrics.md)).
- G2: Sell-out rate doesn't rise (guardrail).
- G3: Owner effort ≤ 2 min/day.
- G4: Prove impact with a pre-registered switchback. SYNTHETIC in this project.

**Non-goals**
- Forecast accuracy for its own sake. ₹ decides, not WAPE.
- Replacing the owner's judgement. Overrides always win.
- Running the shop's billing or stock.
- Any GenAI feature.

## 5. Solution overview
Owner logs in a Google Sheet → nightly pipeline (ingest → checks → censored demand → AutoETS → newsvendor → rounding → experiment arm) → tomorrow's list in the Sheet, email and WhatsApp text, plus an owner web view → weekly ₹ report. See the [to-be process](ba/process-to-be.md).

**Key design choices**
| Choice | Why | Alternative rejected |
|---|---|---|
| ₹ lost as the metric | It's what the owner feels, and it trades waste against sell-outs per item | WAPE: a model can be accurate and still lose money |
| Newsvendor quantile | Formalises the buffer owners already add (T1) but sets it per item | Point forecast + flat buffer: the current habit |
| AutoETS over LightGBM | Best ₹ in the backtest; simplest model that wins | LightGBM: 6% worse, more complex |
| Google Sheet for input | Owners already know it; no install, no login | Custom app: more friction, more to build |
| Switchback, not A/B across businesses | Few businesses; each serves as its own control | A/B across businesses: no power with 2–3 units |
| Concierge delivery on WhatsApp | Free; no Business API verification | WhatsApp Business API |

## 6. Scope
**MVP (v1):** F1 onboarding (admin) · F2 Sheet log · F3 nightly pipeline · F4 owner view · F5 admin view · F6 weekly report · F7 feedback · F8 demo mode. Stories US-1 to US-24 ([backlog](ba/user-stories.md)); everything with RICE ≥ 15.

**Next:** POS CSV import (PP3) · intraday replenishment for sweet shops (PP2) · learn per-business intraday curves automatically.
**Later:** LightGBM as default once multi-business data exists · owner self-signup · weather signal · WhatsApp Business API · ingredient purchasing.
**Won't (v1):** multi-outlet chains · payments · native app · GenAI.
Reasons for each are in [prioritization.md](prioritization.md).

## 7. Metrics
North Star: **₹ lost per item-day** (waste ₹ + estimated lost-sales ₹), per business, vs its own baseline. Inputs: logging compliance, follow rate, owner view opens/week. Guardrails: sell-out rate, owner effort, no item cut to zero, pipeline success ≥ 99%, zero cross-business leaks. Exact SQL: [metrics.md](metrics.md).

## 8. Risks and mitigations
| Risk | Mitigation |
|---|---|
| **No real users**: H2 (logging), H4 (follow) and H5 (pay) can't be tested | Stated everywhere; the simulation treats them as varied inputs; the recruitment kit is ready for a real pilot |
| The gut-feel proxy flatters the model | Gains reported as an upper bound; the switchback varies the proxy's buffer and noise |
| Festival days break the forecast | Holiday/festival calendar; reason text; override |
| Kitchen ignores the list | Trays, printable, the night before, reasons |
| Free-tier limits | Batching, keep-alive, catch-up run, usage logged per run |

## 9. Open questions
1. Do owners think of leftovers in ₹ or in pieces? (Untestable now; the report shows both.)
2. Is one evening decision enough for cafés with lunch and dinner peaks? (Possible two-batch mode, Next.)
3. What is the right default intraday curve for Indian bakeries? (CC0 Edinburgh data vs linear; decide in Stage 6.)
4. Would a supplier or POS partner distribute this for free? (GTM, Stage 11.)
