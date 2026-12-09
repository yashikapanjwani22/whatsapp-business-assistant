# Decision log

## D1 · 2026-12-09 · No first-hand recruitment: secondary discovery + SYNTHETIC pilot
**Context:** The plan called for real discovery interviews (5–8) and a live pilot with 2–3 businesses. The project owner cannot recruit or interview businesses.

**Options considered**
1. Invent interviews and personas and present them as real: **rejected**. This breaks the research- and data-honesty rules, and it would fall apart under interview questioning.
2. **Chosen:** (A) secondary discovery from public owner, researcher and regulator evidence; (B) proto-personas clearly labelled as assumption-based; (C) the Section 8 fallback, a SYNTHETIC switchback that simulates owner gut-feel behaviour on a public dataset.
3. Online survey or one phone call: not chosen for now. It can be added later at no cost to the rest of the plan.

**Consequences**
- Discovery = [secondary-evidence.md](../research/secondary-evidence.md), [synthesis.md](../research/synthesis.md), [personas.md](../research/personas.md), all labelled.
- Pilot = SYNTHETIC. It is labelled SYNTHETIC in every file, chart title and README section, and it is **never** called a pilot with real businesses.
- **H2 (logging), H4 (follow rate) and H5 (willingness to pay) cannot be tested.** They are reported as untested, with the simulation's assumptions about them stated as inputs, not findings.
- H1 and H3 can be partly tested: H1 from secondary evidence, H3 by backtest and simulation.
- Portfolio story changes from "proved with real users" to **"built and validated on real sales data with a pre-registered simulated experiment; ready to pilot"**. The case study says plainly that this has the same no-real-users gap as Nudge.
- The recruitment kit stays in the repo, so a real pilot can start later without new work.
- Stages 8 (UAT with owners), 9 (live pilot check-ins) and 11 (pricing conversations) become: UAT against the user stories by the project owner; a simulated pilot run; pricing from desk research only (H5 untested).

## D2 · 2026-12-09 · Data-model additions for metrics
**Context:** writing exact SQL for [metrics.md](metrics.md) exposed two gaps in the planned data model (project brief §6).
**Decision:** add two tables in the Stage 5 migrations:
- `demand_estimates(item_id, log_date, demand_est, method, run_id)`: the censored-demand estimate, computed once in Python (`prepwise.demand`) and stored. Metrics read it rather than re-implementing the rule in SQL.
- `business_days(business_id, day, is_open)`: whether the shop was open (a "Closed today" tick in the Sheet; default open). It is the denominator for logging compliance.

Also: `recommendations` is unique on `(item_id, target_date)` (the latest run wins, keeping runs idempotent).
**Consequence:** the ₹ rule exists in two forms, the SQL view `core_item_day` (logged data) and `prepwise.costs.money_lost` (simulation/backtest). A Stage 6 test asserts they agree on a fixture.
