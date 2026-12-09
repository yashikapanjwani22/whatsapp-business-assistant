# UAT plan

*Written in Stage 8.* The test cases are the acceptance criteria `TC-n.m` in [user-stories.md](user-stories.md). There is no pilot business ([D1](../decision-log.md)), so the **product owner runs UAT**, in two parts:
- **A. Automated:** the pytest suite. Every test named below must pass in CI on the commit being accepted.
- **M. Manual:** the product owner checks the live system (Sheet, email, owner link, admin) using a test business, **UAT-bakery**. Evidence is a screenshot or log line saved in `docs/ba/img/uat/` (no personal data).

A story is accepted when all its TCs pass. The product owner signs off at the bottom. A failed TC gets a Jira bug; the story stays in the UAT column.

## Test business for the manual checks
- **UAT-bakery:** onboarded by `prepwise onboard` on the Stage 5/6 test Sheet, with items Pav, Bun, Rusk and Cream roll. Those match the generated rows already in that Sheet, which give it a baseline.
- Its status is set to pilot, and `prepwise plan-experiment` plans it from tomorrow.
- It runs in the **real** nightly job, so its list, Sheet write-back and digest email are the production path.
- After sign-off it is removed with `prepwise delete-business` (TC-21.1, live).

## Cases

Prio = MoSCoW. A = automated test file (`tests/…`). M = manual step.

| TC | Prio | A: automated evidence | M: manual check (product owner) | A | M |
|---|---|---|---|---|---|
| 1.1 | Must | test_onboarding_db | `prepwise onboard` creates UAT-bakery; output shows status onboarding and no personal data | ☐ | ☐ |
| 1.2 | Must | test_onboarding | n/a | ☐ | – |
| 2.1 | Must | test_onboarding | `prepwise add-items` prints each item's critical ratio | ☐ | ☐ |
| 2.2 | Must | test_onboarding | n/a | ☐ | – |
| 2.3 | Must | test_onboarding (CSV import) | Import `docs/examples/items-example.csv`; invalid rows are listed with reasons | ☐ | ☐ |
| 3.1 | Must | test_onboarding_db | `prepwise setup-sheet` on the test Sheet: Daily log tab, protected columns, validation | ☐ | ☐ |
| 3.2 | Must | test_onboarding_db | Open UAT-bakery's link: only UAT-bakery shows | ☐ | ☐ |
| 4.1 | Must | n/a | On an Android phone, fill Left for every row of one day; **time it (≤ 2 min)** | – | ☐ |
| 4.2 | Must | test_onboarding, test_pipeline_units | Type Left > Made in the Sheet: the cell is flagged; next run lists `left_over_more_than_made` | ☐ | ☐ |
| 4.3 | Must | test_pipeline_db | Run `prepwise run --code UAT-bakery --force` twice; no new rows the second time | ☐ | ☐ |
| 5.1 | Must | test_pipeline_db | n/a | ☐ | – |
| 5.2 | Must | test_onboarding | Type 23:30 as a sell-out time: the Sheet rejects it | ☐ | ☐ |
| 6.1 | Must | test_pipeline_units | After the 22:30 run, tomorrow's rows are in the Sheet (treatment day: numbers shown) | ☐ | ☐ |
| 6.2 | Must | test_pipeline_units | On a control day the banner says "prep as usual" and Recommended is blank (D5) | ☐ | ☐ |
| 7.1 | Must | test_pipeline_units | n/a | ☐ | – |
| 7.2 | Must | test_pipeline_units | A new item's reason starts "New item" | ☐ | ☐ |
| 7.3 | Must | test_pipeline_db checks the estimate; the run forecasts from estimated demand (D5) | n/a | ☐ | – |
| 8.1 | Must | test_views_db | On a treatment day the owner view lists every active item with a reason ≤ 60 characters | ☐ | ☐ |
| 8.2 | Must | n/a | Chrome DevTools → Network "Slow 3G" on the awake app: list visible in < 3 s | – | ☐ |
| 8.3 | Must | n/a | Print view → browser print preview: one A4 page, large numbers | – | ☐ |
| 9.1 | Must | test_pipeline_db | The digest email arrives after the 22:30 run, with a wa.me link that opens WhatsApp with the list | ☐ | ☐ |
| 9.2 | Must | test_pipeline_db | n/a (seen live in Stage 6) | ☐ | – |
| 10.1 | Must | test_pipeline_units | n/a | ☐ | – |
| 10.2 | Must | test_pipeline_units | n/a | ☐ | – |
| 11.1 | Must | test_views_db, test_views_units | Change Bun to 50 with reason Order: it shows "you changed" and Made in the Sheet becomes 50 | ☐ | ☐ |
| 11.2 | Must | n/a (Streamlit form) | Save with no reason: "Pick a reason" appears; nothing is saved | – | ☐ |
| 12.1 | Must | test_report_datarights | `prepwise weekly-report --code UAT-bakery --week-end <last Sunday>`: email arrives with the PDF | ☐ | ☐ |
| 12.2 | Must | test_report_datarights | n/a | ☐ | – |
| 12.3 | Must | test_report_datarights | n/a | ☐ | – |
| 13.1 | Should | test_views_db | Owner view shows "This week" waste ₹ and lost-sales ₹ with "usual" | ☐ | ☐ |
| 13.2 | Should | test_views_db | n/a | ☐ | – |
| 14.1 | Must | test_pipeline_db | (same as 4.3) | ☐ | – |
| 14.2 | Must | test_pipeline_db (3 × 30 items) | Check the Actions log: the nightly job's run step takes < 2 min | ☐ | ☐ |
| 14.3 | Must | test_pipeline_db | n/a | ☐ | – |
| 15.1 | Must | test_pipeline_units | `prepwise plan-experiment` twice with the same seed prints the same calendar | ☐ | ☐ |
| 15.2 | Must | test_pipeline_db | n/a | ☐ | – |
| 16.1 | Must | test_pipeline_units | (seen in 4.2) | ☐ | – |
| 16.2 | Must | test_pipeline_units | n/a | ☐ | – |
| 16.3 | Must | test_pipeline_units, test_views_db | Skip logging one day: admin view compliance drops; the run lists `missing_day` | ☐ | ☐ |
| 17.1 | Must | test_pipeline_db | n/a (seen live in Stage 6) | ☐ | – |
| 17.2 | Must | test_pipeline_db | n/a | ☐ | – |
| 18.1 | Should | test_views_units | Open `/?page=admin` signed out: sign-in form only | ☐ | ☐ |
| 18.2 | Should | test_views_db | Sign in: UAT-bakery shows compliance, follow rate, WAPE, CR per item | ☐ | ☐ |
| 19.1 | Should | test_views_db | After opening and printing the owner view, `events` has owner_view_opened / prep_list_printed | ☐ | ☐ |
| 19.2 | Should | test_views_db (props are dates, reasons, ratings) | n/a | ☐ | – |
| 20.1 | Should | test_report_datarights | `prepwise export-business --code UAT-bakery`: 4 CSVs | ☐ | ☐ |
| 20.2 | Should | test_report_datarights | n/a | ☐ | – |
| 21.1 | Must | test_report_datarights | Final step: `prepwise delete-business --code UAT-bakery --yes` | ☐ | ☐ |
| 21.2 | Must | test_onboarding_db | `prepwise rotate-link --code UAT-bakery`; the old link says "doesn't work any more" | ☐ | ☐ |
| 22.1 | Should | test_views_db | Submit 4 stars in the owner view; it appears in the admin view | ☐ | ☐ |
| 22.2 | Should | test_views_units | n/a | ☐ | – |
| 23.1 | Should | n/a (Streamlit page) | Open `/?demo=1` and `/?page=admin&demo=1`: the DEMO DATA banner is on every page | – | ☐ |
| 23.2 | Should | test_views_db (demo stays out of core_item_day) | n/a | ☐ | – |
| 24.1 | Could | test_views_db | Add a check-in note in the admin view; it appears in the list | ☐ | ☐ |

## Results
*Filled in during the UAT session: date, commit, CI run, and per TC pass/fail with evidence.*

## Sign-off
| Role | Name | Date | Decision |
|---|---|---|---|
| Product owner | *(product owner)* | | ☐ Accept · ☐ Accept with listed bugs · ☐ Reject |
