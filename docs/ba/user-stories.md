# User stories: Prepwise v1

Format: each story has a metadata line, the story, and acceptance criteria written as Given/When/Then. Each criterion is also a test case (`TC-story.n`) for UAT. Priority uses MoSCoW; points use the Fibonacci scale. **Personas are proto-personas** ([personas.md](../../research/personas.md)).
This file is the single source for [jira-import.csv](jira-import.csv), which `scripts/build_jira_csv.py` generates. Edit here, then re-run the script.

## E1 · Onboarding
*The product owner sets a new business up in under 15 minutes.*

### US-1 · Create a business profile
`Priority: Must · Points: 2 · BR: BR-9 · FR: FR-1`

**As the** product owner **I want** to create a business with its type, city, timezone and opening hours **so that** the pipeline knows when the day starts and ends.

- **TC-1.1** Given a new business code, when I run `prepwise onboard` with valid details, then a business row exists with status "onboarding" and no personal data.
- **TC-1.2** Given closing time earlier than opening time, when I submit, then it is rejected with a clear message.

### US-2 · Add items with their money facts
`Priority: Must · Points: 3 · BR: BR-2, BR-9 · FR: FR-2`

**As the** product owner **I want** to enter each item's price, cost, salvage value, tray size, shelf life and display minimum **so that** recommendations weigh waste against sell-outs correctly.

- **TC-2.1** Given price 20, cost 8, salvage 2, when I add the item, then it is saved and its critical ratio shows as 0.67.
- **TC-2.2** Given a cost ≥ price or a salvage > cost, when I add the item, then it is rejected and nothing is saved.
- **TC-2.3** Given an item catalogue CSV of 30 rows, when I import it, then all valid rows are saved and invalid rows are listed with reasons.

### US-3 · Set up the owner's Sheet and secret link
`Priority: Must · Points: 5 · BR: BR-3, BR-7, BR-9 · FR: FR-3, FR-13`

**As the** product owner **I want** one command to turn a blank shared Sheet into the owner's log, and a personal link **so that** a new business is ready in minutes.

- **TC-3.1** Given an onboarded business and a blank Sheet shared with the service account and the owner, when I run `prepwise setup-sheet`, then the Sheet has a "Daily log" tab with validation, protected columns and Hindi labels, and running it again changes nothing.
- **TC-3.2** Given the generated link, when it is opened, then the owner view loads for that business only, and the database stores only a hash of the token.

## E2 · Daily logging
*The owner records the day in under 2 minutes.*

### US-4 · Log made and left over
`Priority: Must · Points: 3 · BR: BR-3 · FR: FR-3, FR-4`

**As an** owner **I want** to fill in how much I made and how much was left at closing, on my phone **so that** Prepwise learns my real demand without taking my time.

- **TC-4.1** Given today's rows pre-filled with items, when I enter left over for 20 items on an Android phone, then it takes ≤ 2 minutes (timed in UAT).
- **TC-4.2** Given left over > made, when I type it, then the Sheet flags the cell and the pipeline records a data-quality warning.
- **TC-4.3** Given I logged today, when the nightly run reads the Sheet, then the rows appear in the database exactly once (re-running changes nothing).

### US-5 · Note when an item sold out
`Priority: Must · Points: 2 · BR: BR-3 · FR: FR-3, FR-6`

**As a** counter staff member **I want** to note the time an item ran out **so that** Prepwise knows demand was higher than what we sold.

- **TC-5.1** Given an item sold out at 14:00 on an 08:00–20:00 day with a linear profile, when the nightly run processes it, then demand is estimated at 2× sales.
- **TC-5.2** Given a time outside opening hours, when entered, then the Sheet rejects it.

### US-6 · Tomorrow's rows appear in my Sheet
`Priority: Must · Points: 3 · BR: BR-1 · FR: FR-11`

**As an** owner **I want** tomorrow's rows ready in my Sheet with the recommendation and "made" pre-filled **so that** I only change what was different.

- **TC-6.1** Given a successful nightly run, when I open the Sheet in the morning, then tomorrow's rows exist with the recommended quantity in a protected column.
- **TC-6.2** Given a control day, when I open the Sheet, then the rows say "Today: prep as usual" and the recommendation column is hidden.

## E3 · Prep list
*The owner gets a quantity per item they trust and can act on.*

### US-7 · Quantities balance waste against sell-outs
`Priority: Must · Points: 8 · BR: BR-2 · FR: FR-6, FR-8`

**As an** owner **I want** each item's quantity to reflect how costly a leftover is compared with a lost sale **so that** I stop using one flat buffer for everything.

- **TC-7.1** Given two items with the same forecast but critical ratios 0.5 and 0.9, when quantities are computed, then the 0.9 item gets the higher quantity.
- **TC-7.2** Given an item with < 14 days of history, when quantities are computed, then it uses same-weekday-last-week and the reason says "new item".
- **TC-7.3** Given yesterday's sell-out, when the forecast is made, then it is trained on estimated demand, not raw sales.

### US-8 · See tomorrow's list with reasons
`Priority: Must · Points: 5 · BR: BR-1, BR-4 · FR: FR-9, FR-12`

**As an** owner **I want** a phone-friendly list of what to make tomorrow with a one-line reason per item **so that** I understand and trust the numbers.

- **TC-8.1** Given a treatment day, when I open my link, then I see every active item with its quantity and a reason of ≤ 60 characters.
- **TC-8.2** Given a slow 3G connection, when the app is awake, then the page renders in < 3 s.
- **TC-8.3** Given I tap "Print", when the print view opens, then it fits on one A4 page with large numbers.

### US-9 · Receive the list on WhatsApp or email
`Priority: Must · Points: 3 · BR: BR-1 · FR: FR-11`

**As an** owner **I want** the list sent to me the night before **so that** I don't have to open anything to know what to make.

- **TC-9.1** Given a successful run by 23:59, when it finishes, then an email with the list is sent and a wa.me message text is available to the product owner.
- **TC-9.2** Given the run failed, when morning comes, then no new list is sent and the previous one is marked "not updated".

### US-10 · Numbers I can actually make
`Priority: Must · Points: 2 · BR: BR-2, BR-5 · FR: FR-8`

**As a** baker **I want** quantities in whole trays and never below the display minimum **so that** I can follow the list without doing maths.

- **TC-10.1** Given tray size 12 and a raw quantity of 17, when rounded, then the list shows 12; for 18, it shows 24.
- **TC-10.2** Given an active item with a forecast of 0, when quantities are computed, then the display minimum is used and the item is not set to 0.

### US-11 · Override a number and say why
`Priority: Must · Points: 3 · BR: BR-5 · FR: FR-12`

**As an** owner **I want** to change any number and pick a reason (order, weather, festival, other) **so that** I stay in control and Prepwise learns from it.

- **TC-11.1** Given a recommended 40, when I enter 50 with reason "bulk order", then the override is saved and shown in tomorrow's Sheet.
- **TC-11.2** Given an override with no reason, when I submit, then I'm asked for a reason (one tap).

## E4 · Insight
*Losses become visible in rupees.*

### US-12 · Weekly ₹ report
`Priority: Must · Points: 5 · BR: BR-4 · FR: FR-15`

**As an** owner **I want** a short weekly report of waste ₹, lost-sales ₹ and 3 items to watch **so that** I know whether my planning is improving.

- **TC-12.1** Given a full week of logs, when Sunday's run finishes, then an email and PDF report are sent with waste ₹, lost-sales ₹ and the change vs my baseline.
- **TC-12.2** Given fewer than 4 logged days, when the report is built, then it says the week is incomplete rather than showing misleading numbers.
- **TC-12.3** Given the demo business, when reports run, then it never receives one.

### US-13 · This week at a glance
`Priority: Should · Points: 3 · BR: BR-4 · FR: FR-12`

**As an** owner **I want** this week's waste ₹ and lost-sales ₹ on my view **so that** I don't wait for Sunday.

- **TC-13.1** Given logs this week, when I open my link, then I see week-to-date waste ₹ and lost-sales ₹ next to my baseline average.
- **TC-13.2** Given no baseline yet, when I open my link, then it says "baseline still being built (N days)".

## E5 · Pipeline and operations
*The system runs every night, reliably, at ₹0.*

### US-14 · Reliable nightly run
`Priority: Must · Points: 8 · BR: BR-1, BR-8 · FR: FR-4, FR-7, FR-11`

**As the** product owner **I want** the nightly run to be idempotent and finish quickly **so that** owners always have a correct list by morning.

- **TC-14.1** Given the same date run twice, when the second run finishes, then the database state is identical.
- **TC-14.2** Given 3 businesses × 30 items on the fixture, when the run executes on a GitHub runner, then it finishes in < 2 minutes.
- **TC-14.3** Given one business's Sheet is unreachable, when the run executes, then the other businesses are processed and the failure is recorded.

### US-15 · Pre-registered experiment calendar
`Priority: Must · Points: 3 · BR: BR-6 · FR: FR-10, FR-14`

**As the** product owner **I want** treatment and control days assigned in advance by a seeded script **so that** the comparison is fair and can't be changed after the fact.

- **TC-15.1** Given a seed and a 4-week window, when the calendar is generated, then each weekday has a balanced number of treatment and control days and re-running gives the same calendar.
- **TC-15.2** Given a day that has started, when anyone tries to change its arm, then the change is refused.

### US-16 · Data-quality checks and alerts
`Priority: Must · Points: 5 · BR: BR-8 · FR: FR-5`

**As the** product owner **I want** bad rows caught and reported **so that** the forecast never learns from typos.

- **TC-16.1** Given rows with left over > made, negatives, duplicates or unknown items, when ingested, then each is flagged with its rule name in the run's warnings.
- **TC-16.2** Given a 5× jump vs the item's recent average, when ingested, then it is flagged but kept.
- **TC-16.3** Given a missing day, when the run finishes, then the admin view shows it under compliance.

### US-17 · Failure alert without harm to owners
`Priority: Must · Points: 3 · BR: BR-8 · FR: FR-20`

**As the** product owner **I want** an email when a run fails, and a lock so runs never overlap **so that** I can fix it before owners notice.

- **TC-17.1** Given a run that raises an error, when it ends, then I get an email naming the business and step, and the run is recorded as failed.
- **TC-17.2** Given a run already in progress, when a second starts, then the second exits without doing anything.

### US-18 · Admin overview
`Priority: Should · Points: 5 · BR: BR-6 · FR: FR-14`

**As the** product owner **I want** one page showing compliance, data-quality alerts, the experiment calendar and accuracy per business **so that** my weekly check-in takes minutes.

- **TC-18.1** Given I'm not signed in, when I open the admin page, then I see the sign-in screen and no data.
- **TC-18.2** Given I'm signed in, when I open a business, then I see logging compliance, follow rate, WAPE and critical ratio per item.

### US-19 · Product analytics events
`Priority: Should · Points: 2 · BR: BR-6 · FR: FR-18`

**As the** product owner **I want** key owner actions recorded as events **so that** I can measure adoption with SQL.

- **TC-19.1** Given an owner opens their view or prints the list, when the action happens, then an event row with business id, name and time is stored.
- **TC-19.2** Given any event, when stored, then its properties contain no personal data (checked by test).

## E6 · Privacy and control
*An owner's data stays theirs.*

### US-20 · Export my data
`Priority: Should · Points: 2 · BR: BR-7 · FR: FR-19`

**As an** owner **I want** a copy of all my logs **so that** my data is mine to keep.

- **TC-20.1** Given a request, when the admin runs the export, then a CSV of that business's logs, recommendations and overrides is produced.
- **TC-20.2** Given the export, when inspected, then it contains no other business's rows.

### US-21 · Delete my data and rotate my link
`Priority: Must · Points: 3 · BR: BR-7 · FR: FR-13, FR-19`

**As an** owner **I want** my data deleted on request, and a lost link replaced **so that** I can trust the tool.

- **TC-21.1** Given a deletion request, when `prepwise delete-business` runs, then no row for that business remains in any table.
- **TC-21.2** Given a rotated link, when the old link is opened, then access is denied.

## E7 · Feedback and demo
*Learn from owners; show the product safely.*

### US-22 · Rate the list
`Priority: Should · Points: 2 · BR: BR-5 · FR: FR-16`

**As an** owner **I want** to rate the list 1–5 and add a comment **so that** the product owner knows what to fix.

- **TC-22.1** Given the owner view, when I tap a rating and submit, then it is stored with the date.
- **TC-22.2** Given a comment longer than 500 characters, when I submit, then it is trimmed and saved.

### US-23 · Public demo
`Priority: Should · Points: 3 · BR: BR-10 · FR: FR-17`

**As a** recruiter or hiring manager **I want** to open a live demo **so that** I can see the product without any real business's data.

- **TC-23.1** Given the demo link, when opened, then every page shows "DEMO DATA (public dataset)".
- **TC-23.2** Given any metric or report query, when it runs, then demo rows are excluded.

### US-24 · Weekly check-in notes
`Priority: Could · Points: 1 · BR: BR-5 · FR: FR-16`

**As the** product owner **I want** to record check-in notes per business **so that** override reasons and feedback can be coded into themes.

- **TC-24.1** Given the admin view, when I save a note for a date, then it appears in that business's history.
