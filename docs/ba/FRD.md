# Functional Requirements Document (FRD): Prepwise v1

Traces to the [BRD](BRD.md). Stories and acceptance criteria are in [user-stories.md](user-stories.md); test cases TC-x.y are the stories' acceptance criteria and will be run in UAT (Stage 8).

## 1. Functional requirements
| ID | Requirement | BR | Feature |
|---|---|---|---|
| FR-1 | Admin can create a business: code (e.g. `P1-bakery-pune`), type, city, timezone, opening and closing time, status (prospect → onboarding → baseline → pilot → ended), consent date | BR-9, BR-7 | F1 |
| FR-2 | Admin can add items with unit price, unit cost, salvage value, batch/tray size, shelf life (days), minimum display quantity and active flag. The system rejects `salvage > cost` or `cost ≥ price` | BR-2, BR-9 | F1 |
| FR-3 | System formats a blank Google Sheet (created by the product owner and shared with the service account, [D4](../decision-log.md)) as the owner's log: "Daily log" tab with date, item, recommended qty (protected), made (default = recommended), left over, sold-out time (HH:MM, validated within opening hours), shop-closed tick; dropdowns, data validation, Hindi labels; re-running is safe | BR-3, BR-9 | F2 |
| FR-4 | Nightly job reads each business's Sheet log, validates the rows and upserts only rows that are new or changed ([D5](../decision-log.md)). Re-running for the same date changes nothing. One business failing never blocks the others | BR-1, BR-8 | F3 |
| FR-5 | Data-quality checks: left over > made; negative values; missing days; sold-out time outside opening hours; sudden 5× jumps; duplicates; unknown items. Logged as warnings or failures on the pipeline run; failures are excluded from training | BR-8 | F3 |
| FR-6 | System estimates unconstrained demand: sold if not sold out, otherwise sold ÷ F(sold-out time), capped at 3×. F is the business's intraday curve if known, else the linear default ([demand.py](../../src/prepwise/demand.py)) | BR-2 | F3 |
| FR-7 | System forecasts next-day demand per item with AutoETS (weekly). Items with < 14 days of history use "same weekday last week", and the reason text says so. Model fitted once per business per night | BR-1 | F3 |
| FR-8 | System computes quantity = critical-ratio quantile (price − cost)/(price − salvage), rounded to whole batches, ≥ minimum display. Never 0 for an active item unless the owner has marked it "pause" | BR-2, BR-5 | F3 |
| FR-9 | System writes a one-line, rule-based reason per item (e.g. "Saturday: usually +40%", "sold out by 2 pm twice last week", "new item: using last week") | BR-4, BR-5 | F3 |
| FR-10 | Experiment calendar generated in advance by a seeded script (blocks balanced by weekday) and immutable once a day starts. The Sheet and owner view show "Today: use Prepwise numbers" or "Today: prep as usual" | BR-6 | F3 |
| FR-11 | System writes tomorrow's rows back to the Sheet, emails the prep lists (Brevo) to the product owner and produces wa.me click-to-send text for each owner ([D5](../decision-log.md)) | BR-1 | F3 |
| FR-12 | Owner view (Streamlit, phone-first): tomorrow's list with reasons, printable version, this week's waste ₹ and lost-sales ₹ vs baseline, "I changed this number because…" form | BR-1, BR-4, BR-5 | F4 |
| FR-13 | Owner view is opened by a per-business secret link. The token is stored only as a hash and can be rotated by the admin | BR-3, BR-7 | F4 |
| FR-14 | Admin view behind Supabase Auth: businesses, logging compliance, data-quality alerts, experiment calendar, model accuracy, critical ratio per item, quick item edits | BR-8, BR-6 | F5 |
| FR-15 | Weekly owner report (email + PDF): waste ₹, sold-outs, ₹ vs baseline, 3 items to watch | BR-4 | F6 |
| FR-16 | Owner can submit a 1–5 rating + text; admin can record weekly check-in notes | BR-5 | F7 |
| FR-17 | Public demo business built from the CC0 dataset (S39), labelled "DEMO DATA (public dataset)" and excluded from all metrics | BR-10 | F8 |
| FR-18 | System records product events (owner_view_opened, prep_list_printed, log_submitted, override_entered, report_opened, feedback_submitted) with no personal data | BR-6 | F3, F4 |
| FR-19 | Admin can export a business's data (CSV) and delete it completely (`prepwise delete-business`) | BR-7 | F1 |
| FR-20 | Every run is recorded (start, end, status, rows in/rejected, warnings, duration). A run lock prevents overlap. On failure, the admin gets an email and the owner keeps the previous list marked "not updated" | BR-8 | F3 |

## 2. Non-functional requirements
| ID | Category | Requirement | Measure |
|---|---|---|---|
| NFR-1 | Performance | Nightly run for 3 businesses × 30 items | < 2 min on a GitHub Actions runner (CI check on a fixture) |
| NFR-2 | Performance | Owner view render after the app is awake | < 3 s |
| NFR-3 | Availability | Pipeline success rate | ≥ 99% of scheduled runs, with a 05:00 catch-up run |
| NFR-4 | Privacy | Row-level security on every table; service key server-side only; no personal data in logs or events | RLS test: business B can't read business A |
| NFR-5 | Security | Secrets only in GitHub/Streamlit secrets or a local `.env`; owner tokens hashed; least-privilege service account | Code review + secret scan (pre-commit) |
| NFR-6 | Usability | Works on a cheap Android phone; ≤ 2 min/day; simple English + Hindi labels; quantities in whole units/trays | UAT task timing |
| NFR-7 | Cost | ₹0; API calls, emails and Actions minutes counted per run | Logged per run |
| NFR-8 | Maintainability | Typed Python, pydantic at boundaries, ruff, pytest ≥ 80% coverage, SQL migrations as files | CI |

## 3. Data requirements
Entities and fields as in the data model (project brief §6): businesses, items, daily_logs, calendar, forecasts, recommendations, experiment_assignments, overrides, pipeline_runs, events, feedback, checkins. Key rules:
- `daily_logs` is unique on `(item_id, log_date)`; `sold_qty` is generated as `made − leftover`; `is_synthetic` and `source` must be set on every row.
- Money fields are in ₹ per unit. `salvage_value ≤ unit_cost < unit_price`.
- No personal data: businesses are identified by code; owner contact details live only in Brevo/Sheets sharing, never in the database.
- Retention: data is deleted within 7 days of a request ([consent note](../../research/recruitment/consent-note.md)).

## 4. Interfaces
| Interface | Direction | Contract |
|---|---|---|
| Google Sheet "Daily log" | Owner → system → owner | Columns as in FR-3; one batchGet + one batchUpdate per business per run |
| POS CSV upload (Next) | Owner → system | date, item, quantity; validated like Sheet rows |
| Email (Brevo) | System → owner, admin | Prep list, weekly report, failure alert |
| wa.me link | System → product owner → owner | Pre-filled text; sent by hand (concierge) |
| Power BI | DB → product owner | Mart views + `prepwise export-powerbi` CSVs |

## 5. Traceability matrix
BR → FR → user story → test cases. A test case ID `TC-n.m` is acceptance criterion *m* of story US-*n*.

| BR | FR | User stories | Test cases |
|---|---|---|---|
| BR-1 | FR-4, FR-7, FR-11, FR-12 | US-6, US-8, US-9, US-14 | TC-6.1–6.2, TC-8.1–8.3, TC-9.1–9.2, TC-14.1–14.3 |
| BR-2 | FR-2, FR-6, FR-8 | US-2, US-7, US-10 | TC-2.1–2.3, TC-7.1–7.3, TC-10.1–10.2 |
| BR-3 | FR-3, FR-13 | US-3, US-4, US-5 | TC-3.1–3.2, TC-4.1–4.3, TC-5.1–5.2 |
| BR-4 | FR-9, FR-12, FR-15 | US-8, US-12, US-13 | TC-8.1–8.3, TC-12.1–12.3, TC-13.1–13.2 |
| BR-5 | FR-8, FR-9, FR-12, FR-16 | US-10, US-11, US-22 | TC-10.1–10.2, TC-11.1–11.2, TC-22.1–22.2 |
| BR-6 | FR-10, FR-14, FR-18 | US-15, US-18, US-19 | TC-15.1–15.2, TC-18.1–18.2, TC-19.1–19.2 |
| BR-7 | FR-1, FR-13, FR-19 | US-20, US-21, US-3 | TC-20.1–20.2, TC-21.1–21.2, TC-3.1–3.2 |
| BR-8 | FR-4, FR-5, FR-20 | US-14, US-16, US-17 | TC-14.1–14.3, TC-16.1–16.3, TC-17.1–17.2 |
| BR-9 | FR-1, FR-2, FR-3 | US-1, US-2, US-3 | TC-1.1–1.2, TC-2.1–2.3, TC-3.1–3.2 |
| BR-10 | FR-17 | US-23 | TC-23.1–23.2 |

*FR-14 (admin view) also serves US-15 to US-18. FR-16 also serves US-24 (check-in notes). A script ([scripts/check_traceability.py](../../scripts/check_traceability.py)) checks that every story's FR and BR references exist and that every FR is covered by at least one story.*
