# Runbook: onboard a business

Target: **≤ 15 minutes** of product-owner time from "agreed" to a working Sheet and owner link (BR-9). The time is measured in Stage 7.

**Before:** consent recorded (see the [consent note](../research/recruitment/consent-note.md)); item list with prices, costs, tray sizes and shelf life collected. Use [items-example.csv](examples/items-example.csv) as the template; its numbers are illustrative.

| # | Step | Command / action | ~min |
|---|---|---|---|
| 1 | Choose a code with no names: `P<n>-<type>-<city>` | e.g. `P1-bakery-pune` | 0.5 |
| 2 | Create the business and load the items | `prepwise onboard --code P1-bakery-pune --type bakery --city Pune --opens 08:00 --closes 20:00 --items items.csv` | 2 |
| 3 | Fix rejected item rows (each is listed with its reason) and re-load | `prepwise add-items --code P1-bakery-pune --items items.csv` | 0–3 |
| 4 | Create a blank Google Sheet in your Drive named `Prepwise · P1-bakery-pune`; share it as **Editor** with the owner and with `prepwise-sheets@prepwise-517210.iam.gserviceaccount.com` (untick "Notify" for the service account) | Google Drive | 1.5 |
| 5 | Format it (the ID is the part of the Sheet URL between `/d/` and `/edit`) | `prepwise setup-sheet --code P1-bakery-pune --sheet-id <ID>` | 0.5 |
| 6 | Send the owner the link printed in step 2 and the Sheet link on WhatsApp; show them the "How to" tab | WhatsApp | 3 |
| 7 | Set status to `baseline` once the first log comes in: from then the nightly run reads the Sheet and writes tomorrow's rows ("prep as usual" while history builds up) | (Stage 7 admin view; until then SQL) | — |
| 8 | After ≥ 14 logged days: pre-register the experiment and set status to `pilot` | `prepwise plan-experiment --code P1-bakery-pune --start <Monday> --weeks 4 --seed <n>` | 1 |

**Lost or leaked link:** `prepwise rotate-link --code P1-bakery-pune`. The old link stops working at once.
**Calendar:** `prepwise load-calendar` once a year (default range 2024–2027).
**Pause an item:** mark it inactive (re-loading the item CSV reactivates it). Active items never get 0.
**Publish the experiment seed** (e.g. in the decision log) before the first experiment day, so the plan is pre-registered.

The owner link is printed **once** and is never stored; only its hash is in the database. Don't paste it into issues, docs or chat logs.
