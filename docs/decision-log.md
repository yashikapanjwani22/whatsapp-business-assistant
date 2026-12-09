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

## D3 · 2026-12-09 · How the database enforces privacy, and small additions to the data model
**Context:** the brief asks for RLS on every table and an owner view reached by a secret link with no login. Supabase Auth only fits the admin.
**Decision**
- The owner view runs each request inside a transaction as the non-login role `prepwise_owner_view`, with the link token in the transaction-local setting `prepwise.owner_token`. Every policy calls `current_business_id()`, a security-definer function that matches the token's sha256 against `businesses.owner_link_token_hash`. A missing or wrong token sees **0 rows**, so isolation doesn't depend on app code passing the right id.
- The pipeline and admin view connect server-side as the table owner. Supabase's `anon`/`authenticated` roles have no table privileges, so the Data API exposes nothing.
- Blinding is enforced in the database: the owner role can see only `treatment` recommendations (FR-10).
- Additions to the brief's model: `log_source` gains `'synthetic'` (with a check that `is_synthetic` matches); `businesses.is_demo`; `overrides.reason` is an enum (order/weather/festival/other) plus an optional note (US-11); a unique partial index serves as the pipeline run lock (FR-20); a trigger stops changes to experiment days that have started.
**Consequences:** the app must use `db.as_owner()` for every owner-view query; that is a code-review rule for Stage 7. Tests prove isolation against real Postgres in CI (a service container) and against Supabase in a schema that is rolled back.

## D4 · 2026-12-09 · The product owner creates each Sheet; Prepwise formats it
**Context:** FR-3 planned for Prepwise to create the owner's Sheet. Google service accounts have no Drive storage of their own, so they can't own new files, and the workaround (domain-wide delegation) needs Google Workspace.
**Decision:** the product owner creates a blank Sheet in their own Drive and shares it with the owner and with `prepwise-sheets@…` as Editor. `prepwise setup-sheet` then formats it: tabs, Hindi/English headers, validation, warning-only protection of Prepwise columns, the first day's rows. Re-running is safe and never overwrites logged rows.
**Consequences:** about 1 extra minute per onboarding. The owner's email stays in Drive sharing and never passes through Prepwise (good for BR-7). Protection is *warning-only*: true locking would also lock out the product owner. FR-3 and US-3/TC-3.1 were reworded; the Jira CSV was regenerated.

## D5 · 2026-12-09 · How the nightly pipeline works
**Context:** Stage 6 built FR-4 to FR-11 and FR-20. A few details weren't fixed by the FRD.
**Decisions**
- **No watermark; changed-row upsert instead.** Each night reads the whole Daily log (a year is ~11k rows, a single API call) and upserts only rows whose values changed (`is distinct from`). This is simpler than a watermark, also catches the owner correcting an older day, and makes re-runs no-ops (TC-14.1). FR-4 was reworded.
- **Who gets the email.** Prepwise stores no owner contact details (BR-7, D4). The nightly digest goes to the product owner (`PREPWISE_ADMIN_EMAIL`) with each business's list and a wa.me link (no phone number) that opens WhatsApp with the list ready to send. FR-11 was reworded. The demo business is never notified.
- **Target date.** A run after noon local time plans tomorrow (the 22:30 run); a run before noon plans today (the 05:00 catch-up), which skips businesses already done for that date.
- **Bookkeeping.** New table `run_businesses` (migration 0005): one row per business per run with the status, the failing step and the data-quality issues. `pipeline_runs` gains `target_date` and `stats` (usage counters, NFR-7). A run stuck as 'running' for over 2 hours releases the lock.
- **Data quality.** Failures (row rejected, never trained on): bad value, missing date, Made missing, unknown item, negative, Left > Made, duplicate. Warnings (row kept): sold-out time outside opening hours or with Left > 0 (the time is dropped, because the database requires "sold out ⇒ nothing left"), 5× jump vs the item's 14-day average, missing day (last 7 days).
- **Control days in the Sheet.** Recommended and Made are left blank and the banner says "prep as usual". Hiding the column per day isn't possible in Sheets, so blank cells are the blinding. TC-6.2 is met this way.
- **Quantile for the newsvendor.** Point forecast + the q-quantile of the item's last 56 one-step errors. The backtest used rolling out-of-sample errors; nightly, ETS's in-sample one-step errors stand in (no extra fits). Items with < 14 errors use the point forecast.
- **Baseline businesses** get the full run (logs, demand, forecasts, recommendations stored as `control`), so the model's accuracy can be measured before the experiment starts.
- **Experiment calendar.** Day-level switchback, each weekday split equally between arms over whole weeks, seeded (`prepwise plan-experiment`). `block_id` is the week. A pilot day with no plan is shown as control, with a warning.
**Consequences:** the 3 × 30-item fixture runs in about 16 s against Supabase from India, well inside the 2-minute budget (NFR-1). The holiday calendar isn't a model input (the backtest didn't test it); festivals only add a "check if you need extra" reason.

## D6 · 2026-12-09 · How the owner and admin views work, and the demo business
**Context:** Stage 7 built FR-12 to FR-14, FR-16 to FR-18 as one Streamlit app on Community Cloud (free).
**Decisions**
- **One app, routed by URL.** `?b=<token>` is the owner view, `&print=1` its print layout, `?page=admin` the admin view, `?demo=1` the public demo. The landing page `/` shows no data.
- **The token is the only key on the owner side.** Every owner read and write runs in one transaction as the `prepwise_owner_view` role with the token set, so RLS decides what is visible (D3). The app never passes a business id. A wrong or rotated token sees "this link doesn't work". Control-day numbers stay hidden by RLS as well as by the page.
- **Admin sign-in** is Supabase Auth (email + password created in the Supabase dashboard), checked against `PREPWISE_ADMIN_EMAIL`. Admin queries run as the table owner after sign-in. The password is never stored in the session.
- **Overrides (US-11)** need a reason. They are saved to `overrides`, shown on the list as "you changed: X (was Y)", written into the Sheet's Made cell straight away when the row exists (best effort), and applied by the next nightly write-back otherwise.
- **"This week" card (US-13).** Waste ₹ and lost-sales ₹ Monday to yesterday, against "usual" = the baseline's average ₹ per logged day × days logged this week. It needs at least 7 baseline days; before that it says the baseline is still being built. It reads `item_day_all` (migration 0006), the same ₹ rule as `core_item_day` without the demo filter, so the demo can show its own numbers. Metrics still use `core_item_day`, which excludes demo rows.
- **Demo business (FR-17)** from the CC0 Bread Basket dataset (S39): 7 daily items, the 161-day history looped with weekdays aligned, a simulated owner (gut feel = same weekday last week + 15%, as in the backtest; Prepwise's number on treatment days), illustrative ₹ prices. A 28-day baseline, then a seeded switchback calendar added in 2-week blocks that never change once written. `prepwise demo-tick` runs nightly before `prepwise run`. Every demo page carries the banner "DEMO DATA (public dataset)", and the demo can't save overrides or ratings. Its admin view is read-only and shows only the demo business. The demo's ₹ by arm is a simulation, not evidence.
- **Events (FR-18):** `owner_view_opened` (or `prep_list_printed`) once per browser session, `override_entered`, `feedback_submitted`. Props hold dates, reasons and ratings only. The demo records none.
**Consequences:** the app holds one shared database connection per server process (traffic is a handful of users). Streamlit Cloud apps sleep after a few days without visits, so the first visit after a quiet spell is slow (NFR-2 is measured on a warm app).

## D7 · 2026-12-09 · How the SYNTHETIC switchback is run
**Context:** Stage 8 starts the experiment, and there are still no real businesses (D1). The brief's Section 8 fallback is a SYNTHETIC switchback on public data. The product owner chose to **replay it in one go** rather than run it live for six weeks.
**Decisions**
- **Real pipeline, simulated owner.** Each simulated day, the real `run_pipeline` plans the next day from the owner's Sheet. A simulated owner (gut feel = last week + 15%, noise, 85% follow rate, 1% typos) preps and logs. Only the Sheet is simulated, kept in memory. So the data-quality checks, censored demand, forecast, quantities and write-back are all exercised as in production.
- **Three businesses from two public datasets:** the French bakery (S27) in two seasons, and Bread Basket (S39). The French pair is one shop, so in effect there are two shops. This is stated in the design.
- **Simulated dates** (26 Oct – 6 Dec 2026), 14 baseline days, then 4 switchback weeks. The calendars and every parameter are pre-registered in [experiment-design.md](experiment-design.md), committed before any switchback day is played.
- **Kept apart from real operations:** `businesses.is_synthetic` (migration 0007). The real nightly run, the weekly report and the digest never include them. Their rows carry `source = 'synthetic'` and `is_synthetic = true`. When the replay ends, they are set to `ended`.
- **Precision stated up front:** the minimum detectable effect is about ₹175 per item-day (≈ 38%), against a backtest effect of about 33%. A null result will be reported as "not shown".
- **UAT** uses a separate real-path test business (UAT-bakery) on the test Sheet, because synthetic businesses don't go through Google Sheets or email. It is deleted after sign-off.
- **Stage 7 gaps closed here:** the weekly ₹ report with a PDF (US-12, Must), `delete-business` (US-21, Must) and `export-business` (US-20).
**Consequences:** Stage 9 is the switchback replay plus monitoring (compliance, data quality, iteration log). Stage 10 analyses it against the pre-registered rule. The result speaks to the model against a mechanical owner, not to real adoption.

