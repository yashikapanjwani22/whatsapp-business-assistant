# Progress log

## 2026-12-09 · Stage 1: setup and desk research
**Done**
- Repo scaffold: `src/prepwise` package (pydantic-settings config validated at start-up, secrets as `SecretStr`; typer CLI with `version`, `check-config`), pytest (8 tests, 100% coverage, 80% gate), ruff lint + format, pre-commit, GitHub Actions CI (Python 3.12), `.env.example`, `.gitignore` (secrets, raw/pilot data and real recruitment lists ignored), MIT licence, README skeleton.
- R1 desk research: [market-sizing.md](../research/market-sizing.md), [competitors.md](../research/competitors.md), 28 sources in [sources.csv](../research/sources.csv).
- R2 recruitment kit: walk-in pitch, WhatsApp/Instagram scripts (EN + HI), one-pager, consent note (EN + HI), target-list and funnel templates.
- R3 [interview guide](../research/interview-guide.md) with observation checklist and data questions.
- [hypotheses.md](hypotheses.md) created; all H1–H5 open.

**Key numbers (cited)**
- India food services ₹5,69,487 crore FY24, 56.2% unorganised (S01, S02).
- Small/unorganised bakery operations ~1.26 lakh (S09); range 85k–1.26 lakh used.
- No reliable public figure for Indian food-service waste (S14).

**Key estimates (assumption-driven, low confidence)**
- TAM ~5.8 lakh outlets / ~₹346 crore per year; SAM ~86k outlets / ~₹52 crore; SOM 500 outlets / ₹30 lakh over 3 years.
- Illustrative saving ₹1,800/month per small bakery vs an assumed ₹500/month price.

**Decisions**
- Bottom-up sizing uses the conservative bakery count (1.26 lakh). The undated "10 lakh unorganised bakeries" figure is excluded.
- Competitor gap: Indian tools record stock but don't recommend prep quantities; forecasting tools that do are built for US/EU chains at USD 79–149 per location per month. To confirm through demos.
- Price risk (H5) is coupled to waste size (H1), so baseline logging must capture waste ₹ and lost-sales ₹ from day 1.
- Stage 2 dataset candidates: French bakery transactions (Kaggle, has time of sale for the intraday curve; licence to confirm) and the Mendeley bakery inventory dataset.
- Python 3.12 in CI. `tzdata` added as a dependency so Windows has timezone data.

**Waiting on the user:** start recruitment (checklist given in chat); download the Stage 2 dataset.
**Next:** Stage 2, the public-data backtest.

## 2026-12-09 · Decision D1 + Stage 3: discovery synthesis (secondary)
**Done**
- [Decision D1](decision-log.md): the project owner can't recruit or interview businesses. Chosen path: secondary discovery, labelled proto-personas, SYNTHETIC switchback (Section 8 fallback). Inventing interviews was rejected.
- [Secondary evidence log](../research/secondary-evidence.md) E01–E13; 10 new sources (S29–S38), 38 in total.
- [synthesis.md](../research/synthesis.md): 6 themes, 3 JTBD, inferred as-is process, quantified pains, open assumptions. Verdict **ADJUST**: target bakeries and cafés with ≤1-day-shelf-life items; sweet shops secondary; made-to-order home bakers out.
- [personas.md](../research/personas.md): 3 proto-personas + 1 bad-fit, all labelled as assumption-based.
- [hypotheses.md](hypotheses.md): H1 partly supported (thin, secondary); H2, H4, H5 marked untestable; README honesty sections updated.

**Key numbers:** ~75% of 63 Mumbai restaurant owners prepare 10–20% extra food (S29). Milk sweets shelf life ~2–3 days (S32).

**Corrections:** S28 (Mendeley 7s3ys9ntnz) is a Stuttgart *restaurant* dataset with 7 items, not a bakery one. It remains the fallback backtest dataset.

**Insight that shapes the product:** owners already add a flat buffer (T1). Prepwise's newsvendor quantity is "the right buffer per item", which is a clearer pitch than "forecasting".

**Waiting on the user:** Stage 2 dataset (Kaggle French bakery: licence check + download, or OK for me to download the Mendeley fallback).
**Next:** Stage 2 backtest, then Stage 4 requirements (built on the proto-personas, labelled).

## 2026-12-09 · Stage 2 prep: datasets acquired
**Done**
- Licences checked on the Kaggle pages:
  - **French bakery daily sales** (S27): "Data files © Original Authors", *not* open. An earlier note said CC0; that was wrong and is corrected. Decision: use it for a **private backtest only**. The raw file stays git-ignored and only aggregate results are published.
  - **Bread Basket, Edinburgh** (S39): **CC0**. Used for the public demo business and as a second backtest.
- Both downloaded through the browser pane by the project owner's Kaggle account into `data/raw/french_bakery/` and `data/raw/bread_basket/` (git-ignored).
- First profile:
  - French: 600 open days (Jan 2021 to Sep 2022), 149 items, 33 sold on ≥80% of days, which matches the "5–30 daily perishables" persona. Sales run 07:01–20:01. 1,295 rows have negative quantity (returns or corrections; needs a data-quality rule).
  - Edinburgh: 20,507 rows, 94 items, 159 trading days. The dates parse inconsistently (day/month order), to fix in staging.
- `pandas` added as a dependency.

**Next:** Stage 2 backtest: staging SQL in DuckDB, daily item demand, censoring from the intraday curve, baselines, ETS, LightGBM, newsvendor, ₹ evaluation.

## 2026-12-09 · Stage 2: public-data backtest (BACKTEST)
**Done**
- Modules: `costs` (₹ lost metric, critical ratio; the only home of these rules), `newsvendor` (batch rounding, display minimum), `demand` (intraday profile and censored-demand estimate, capped at 3×), `models` (baselines, gut-feel proxy, error quantiles, AutoETS via statsforecast, LightGBM global point + quantile), `backtest` (DuckDB staging/core SQL, rolling-origin run, bootstrap CIs, model choice), CLI `prepwise backtest`.
- [notebooks/01_backtest.py](../notebooks/01_backtest.py) (jupytext) + executed `.ipynb`; charts in `docs/img/`; [backtest-results.md](backtest-results.md).
- Tests: 39 passing, 99% coverage (fixture CSV in the dataset's format; leakage checks on features and baselines).

**Key numbers (BACKTEST, public data; 30 items, 5,370 item-days per method)**
- ₹ lost per item-day: gut-feel proxy 440 → AutoETS 295 (**−32.9%**, 90% CI ₹ −169 to −120). AutoETS is better on 30/30 items.
- vs same weekday last week: AutoETS −29.7% (CI ₹ −148 to −102). **H3 kill signal not triggered.**
- Waste units 27.7% → 18.2% of demand; WAPE 36.5% → 25.5%.
- AutoETS wins under every cost/buffer scenario tested (gain 32–59%).
- Intraday curve: 35% of units sold by 10:00, 72% by 12:00, 88% by 14:00.

**Decisions**
- v1 model = AutoETS + per-item error quantile; same-weekday-last-week as the cold-start rule; LightGBM kept as a candidate.
- LightGBM's native API is used (avoids a scikit-learn dependency).
- The gut-feel proxy is mechanical and probably worse than a real owner, so the gains are an upper bound. This is stated wherever the numbers appear.

**Notes:** AutoETS rolling CV takes ~90 s for 30 items × 238 days locally. The nightly pipeline fits once per item per night, so it won't hit this. The full notebook runs in ~3.5 min.
**Next:** Stage 4, requirements (stakeholder map, process maps, BRD, FRD, user stories + Jira CSV, PRD, RICE, metrics, wireframes, RACI, gap analysis), built on the proto-personas and labelled.

## 2026-12-09 · Stage 4: requirements and BA artefacts
**Basis:** proto-personas, secondary evidence and the backtest. No stakeholder was interviewed ([D1](decision-log.md)), and every BA document says so.

**Done**
- [Stakeholder map](ba/stakeholder-map.md) (interest/influence grid + engagement plan) and [RACI](ba/RACI.md).
- Process maps: [as-is](ba/process-as-is.md) and [to-be](ba/process-to-be.md) as Mermaid, plus `.drawio` sources generated by `scripts/build_process_maps.py`. PNG export is a manual step.
- [BRD](ba/BRD.md) (6 objectives, 10 business requirements, risks, sign-off) and [FRD](ba/FRD.md) (20 FRs, 8 NFRs, data rules, interfaces, traceability matrix BR → FR → story → test case).
- [User stories](ba/user-stories.md): 7 epics, 24 stories, 84 points (Must 66 / Should 17 / Could 1), 54 Given/When/Then test cases. [jira-import.csv](ba/jira-import.csv) is generated from them by `scripts/build_jira_csv.py`; [jira-setup.md](ba/jira-setup.md) covers the import and a 5-sprint plan (2-week sprints).
- [PRD](PRD.md), [RICE prioritisation](prioritization.md) (19 features, MVP cut-off at RICE ≥ 15), [metrics](metrics.md) (North Star ₹ lost per item-day, metric tree, exact SQL for every metric and guardrail), [wireframes](wireframes.md) (4 ASCII screens + Figma steps for 3), [gap analysis](ba/gap-analysis.md).
- Stubs for the [iteration log](iteration-log.md) and the [UAT plan](ba/UAT-plan.md) (Stage 8).
- `tests/test_ba_docs.py`: fails if traceability breaks (unknown BR/FR, an uncovered FR, matrix entries that don't match the stories) or if the Jira CSV is out of date.

**Decisions:** [D2](decision-log.md#d2--2026-12-09--data-model-additions-for-metrics) adds the `demand_estimates` and `business_days` tables, and makes `recommendations` unique on (item, date).

**Manual steps for the project owner:** export the two `.drawio` files to PNG (`docs/ba/img/`); optionally import the Jira CSV and take a screenshot of the backlog; optionally build the 3 wireframes in Figma.
**Next:** Stage 5, accounts and infrastructure (Supabase, Google service account, Brevo, Streamlit Cloud, GitHub secrets). This needs the project owner to create the accounts.

## 2026-12-09 · Stage 5: accounts and infrastructure (part 1)
**Done**
- Supabase project `prepwise` (Mumbai, Free, RLS on new tables) and Google Cloud project `prepwise-517210` (Sheets + Drive APIs, no billing). Both are separate from the project owner's other projects. Details are in [setup.md](setup.md).
- Service account `prepwise-sheets` with no project roles. The key was created by the project owner and written to `.env` by a local command without being displayed. The database password was set by the project owner.
- `prepwise check-config --live` connects to each configured service and exits 1 on failure. Live result: **database OK (Postgres 17.12), Google OK**. Errors report only the exception class, never hosts, users or keys.
- Fix: blank values in `.env` now count as unset (`env_ignore_empty`). Before, an empty Brevo key showed as "configured".
- Dependencies: `psycopg[binary]`, `google-auth[requests]`. Tests: 52 passing, 99.8% coverage. The new tests run without network and check that no secret reaches the output.

**Deferred to the stage that uses them:** Brevo key and sender (Stage 6), GitHub Actions secrets (Stage 6), Streamlit Cloud app (Stage 7).
**Next:** Stage 5 part 2: SQL migrations (data model + D2 tables, RLS policies, the `core_item_day` view), `prepwise migrate`, and an RLS isolation test against Supabase.

## 2026-12-09 · Stage 5: accounts and infrastructure (part 2: database)
**Done**
- Migrations in `supabase/migrations/`: 14 tables (brief §6 + D2), constraints matching `prepwise.costs` (0 ≤ salvage ≤ cost < price), `sold_qty` generated, run-lock index, a trigger that stops changes to experiment days once they've started, the indexes from the brief, and the `core_item_day` view with security_invoker.
- Row-level security per [D3](decision-log.md): the owner view is limited to one business via the hashed link token; wrong or missing token → 0 rows; control-day recommendations hidden; operator tables not granted; Supabase API roles have no table access.
- `prepwise migrate` (checksummed ledger, one transaction per file, `--dry-run`). **Applied to Supabase**; a re-run applies nothing.
- `tests/test_database.py` (22 tests): idempotent and tamper-proof migrations, RLS on every table, no API-role access, constraints, run lock, experiment lock, cross-business isolation for reads and writes, blinding, and **the ₹ rule in SQL equals `money_lost` in Python** (the check promised in D2, done early).
- CI: a Postgres 17 service container runs the database tests on every push.
- Tests: 76 passing with a database, 97% coverage; 54 passing + 22 skipped without one.

**Next:** Stage 5 part 3: Sheet template generator (FR-3), onboarding CLI (`prepwise onboard`, item import, owner token), holiday calendar load.

## 2026-12-09 · Stage 5: accounts and infrastructure (part 3: onboarding)
**Done**
- `prepwise load-calendar`: India public holidays + festival flags from python-holidays (S40), with a festival keyword list. 2026: 18 holidays, 24 festival days. Migration 0004 lets festival-only days (e.g. Raksha Bandhan) carry a name.
- `prepwise onboard` / `add-items` / `rotate-link` (FR-1, FR-2, FR-13): item CSV checked by the same money rules as the database, with each rejected row listed with its column and reason (TC-2.3); a 192-bit owner token, printed once, stored only as sha256; rotating kills the old link (TC-21.2).
- `prepwise setup-sheet` (FR-3, per [D4](decision-log.md)): Daily log / Items / How-to tabs, Hindi + English headers, validation (Left ≤ Made, whole numbers, sold-out time within opening hours, item dropdown, closed checkbox), red highlight on errors, warning-only protection of Prepwise columns. Re-running is safe and never overwrites logged rows. Talks to the Sheets REST API through google-auth, with no extra SDK.
- [Onboarding runbook](runbook-onboarding.md) and [example item CSV](examples/items-example.csv) (illustrative numbers).
- FR-3 and US-3/TC-3.1 reworded for D4; Jira CSV regenerated.
- Tests: 109 passing with a database (96% coverage); 77 passing + 32 skipped without one.
- **Live check (2026-12-09):** a temporary business `TEST-sheet-check` plus a test Sheet. `setup-sheet` ran twice: the second run kept the rows and added no duplicate rules (1 conditional rule, 2 protections). In the Sheet, Made = 10 was accepted; Left = 12 was rejected with the English/Hindi message; a sold-out time of 21:30 was rejected (shop open 08:00–20:00). The temporary business was then deleted from Supabase. The test Sheet stays in the product owner's Drive.
- Calendar loaded on Supabase: 2024-01-01 to 2027-12-31.
- **For Stage 6 ingest:** skip rows with no item (empty rows show unticked "Shop closed" boxes); the Sheet doesn't enforce "sold out ⇒ Left = 0" (the database does), so ingest must flag it as a data-quality warning, not crash.

**Next:** Stage 6, the pipeline: ingest, quality checks, demand, forecast, newsvendor, recommendations, write-back, notifications, events, pipeline_runs, nightly workflow. Needs the Brevo key and GitHub secrets.

## 2026-12-09 · Stage 6: the nightly pipeline
**Done**
- Accounts finished: Brevo sender verified, a restricted API key (send transactional email + read account only), IP blocking off for API keys; the five GitHub Actions secrets added by the product owner. `check-config --live` now also checks Brevo by listing senders, without sending anything. All three services OK. The repo was pushed to GitHub for the first time; CI passes.
- `prepwise run` (package `prepwise.pipeline`), per business in its own transaction: read the Sheet → data-quality checks (FR-5: 7 failure rules, 4 warning rules) → changed-row upsert of logs, open/closed days and `log_submitted` events → censored-demand estimates (FR-6) → AutoETS for items with ≥ 14 days, "same weekday last week" for new ones (FR-7) → critical-ratio quantile, whole batches, never 0 (FR-8) → rule-based reasons ≤ 60 characters (FR-9) → recommendations with the pre-registered arm (FR-10) → write-back to the Sheet (FR-11). Then one digest email with every list and a wa.me link, and an alert naming any failed business and step (FR-20).
- Run lock, stale-lock release, per-business run records (`run_businesses`, migration 0005, applied on Supabase), usage counters per run (NFR-7), `--dry-run`.
- `prepwise plan-experiment`: seeded day-level switchback, balanced by weekday (FR-10, TC-15.1). Started days can't change (TC-15.2).
- Nightly workflow: 22:30 IST plus a 05:00 IST catch-up; started by hand, it defaults to a dry run.
- Design choices recorded as [D5](decision-log.md); FR-4 and FR-11 reworded to match.
- Tests: 176 passing with a database (94% coverage). 61 new: parsing and every data-quality rule, forecasts, quantities and reasons, the experiment plan, write-back, email, and end-to-end runs covering idempotency (TC-14.1), one broken Sheet not blocking others (TC-14.3), the run lock (TC-17.2), catch-up skip, dry run, email failure, rollback on a failed step, and **3 businesses × 30 items in 16 s** (NFR-1 budget: 2 min).
- **Live check (2026-12-09):** a temporary business `TEST-pipeline-check` with 22 days of generated test logs in the Stage 5 test Sheet. Dry run, then a real run for Thu 10 Dec: 154 rows ingested, the planted bad row (Left 14 > Made 10) rejected and named, quantities in whole trays (e.g. Pav 36 = 3 × 12), 7 rows written for tomorrow, digest email accepted by Brevo. A forced re-run added no rows. A treatment day showed the numbers in Recommended and Made and the "use Prepwise numbers" banner. The temporary business was then deleted; the test Sheet keeps the rows.

**Not done / limits**
- Weekly owner report (FR-15) and the owner and admin views (FR-12, FR-14): Stage 7.
- The intraday profile is the linear default for every business (no business has supplied sale times).
- Whether the digest lands in the inbox or in spam (a Gmail sender sent via Brevo) is for the product owner to check.

**Next:** Stage 7: Streamlit owner and admin views, demo business from the public dataset, deploy.

## 2026-12-09 · Stage 7: owner and admin views, demo business
**Done**
- **Owner view** (`?b=<token>`, FR-12/13, phone-first, Hindi + English labels): the list for tomorrow (after noon) or today, a banner for the day's arm ("use Prepwise numbers" / "prep as usual" / "still learning" / "not updated"), item · Make · Why, festival note, a print layout (`&print=1`), "Change a number" with a one-tap reason (US-11), the "This week" ₹ card vs the baseline (US-13), and a 1–5 rating (US-22). Every read and write runs as the owner role with the token, so RLS does the access control (D6).
- **Admin view** (`?page=admin`, FR-14): Supabase Auth sign-in limited to the admin email; per business logging compliance, follow rate, last run with data-quality issues, ₹ lost per item-day by phase and arm, experiment calendar, items (CR, WAPE, ₹ lost/day, overrides) with quick edits, status change, check-in notes and feedback.
- **Overrides reach the Sheet:** saved overrides pre-fill Made on treatment days at the next write-back, and update the Made cell at once when the row is already there.
- **Demo business `DEMO-bakery`** (FR-17) from the CC0 Bread Basket dataset (S39): 7 daily items aggregated into `data/demo/bread_basket_daily.csv`, a simulated owner, 28 baseline days then a switchback experiment, `prepwise demo-tick` in the nightly workflow. Created on Supabase with 56 days: the demo admin view shows baseline / control / treatment side by side (simulated, not evidence). Every demo page is bannered "DEMO DATA (public dataset)"; the demo writes nothing.
- Migration 0006 `item_day_all` (applied on Supabase). Decision D6. Setup steps for Streamlit Cloud and the admin user.
- The web app imports in about 1 s: the date rule moved out of the pipeline module, so the views no longer load the forecasting libraries.
- Tests: 27 new (auth with a fake Supabase, override write-back, form rules, the simulated owner, owner and admin views under RLS, a token that can't touch another business's items, the demo backfill staying out of `core_item_day`). Total coverage 95%; `views/` 100%. The Streamlit pages themselves were checked by hand in a local browser (owner demo, earlier treatment day, admin demo).

**Not done / limits**
- **Deployed (2026-12-09):** https://prepwise.streamlit.app. Checked live: landing page, demo owner view, demo admin view, and the admin sign-in form. Real-admin sign-in waits for the admin user in Supabase Auth.
- The weekly owner report (FR-15) isn't built yet.
- The demo's ₹ prices are assumptions and its owner is simulated, so its arm comparison shows how the analysis will look, not whether Prepwise works.

**Next:** Stage 8: the SYNTHETIC pilot run.

## 2026-12-09 · Stage 8: UAT plan, SOP and the pre-registered SYNTHETIC switchback (part 1)
**Done**
- **Stage 7 gaps closed:**
  - Weekly ₹ report (US-12, Must): `prepwise weekly-report`, a one-page PDF per business plus one email to the admin, on Sunday's run. It says "incomplete" under 4 logged days and never goes to the demo.
  - `prepwise delete-business` (US-21, Must): everything goes by cascade, checked table by table.
  - `prepwise export-business` (US-20): 4 CSVs, that business only.
- **SYNTHETIC switchback machinery** (`prepwise.synthetic`, D7):
  - Three simulated businesses from public data: the French bakery in two seasons, and Bread Basket.
  - Each runs day by day through the **real** nightly pipeline, with a simulated owner and an in-memory Sheet.
  - Migration 0007 (`is_synthetic`, applied on Supabase) keeps them out of the real nightly run, reports and email.
- **[Experiment design](experiment-design.md) (pre-registration):**
  - Arms, seeds, phases, owner parameters, metrics, analysis plan and decision rule.
  - Precision note: the minimum detectable effect is ≈ ₹175 per item-day (38%), so the run is underpowered against the backtest's ≈ 33% effect, and the doc says so.
- **[UAT plan](ba/UAT-plan.md):** every TC, mapped to an automated test and/or a manual check on a real-path test business (UAT-bakery).
- **[Owner SOP](sop-owner.md):** a one-page routine in English and Hindi.
- Decision [D7](decision-log.md).
- Tests: new tests for the report, export, delete, Brevo attachments, the owner rules, the simulated Sheet and a replay through the pipeline in a throwaway schema.

**Not done yet (rest of Stage 8)**
- Commit and push, so the pre-registration is in git before any switchback day, and the nightly job knows to skip synthetic businesses.
- Then on Supabase: `synthetic-setup` and the 14-day baseline replay.
- UAT session with the product owner (needs the admin user in Supabase Auth), then sign-off.

**Next:** Stage 9: the switchback replay (9 Nov – 6 Dec, simulated), monitoring, iteration log.

