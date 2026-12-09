# Proto-personas

> **PROTO-PERSONAS: assumption-based, built from secondary research, NOT from interviews.** These people do not exist. Each persona is a hypothesis stitched together from the [evidence log](secondary-evidence.md); the `Evidence` line shows which parts are backed by evidence and which are assumptions. Names are illustrative labels.

---

## PP1. "The neighbourhood baker": primary
**Business:** single-outlet bakery in a tier-1/2 city, 15–25 items a day (breads, buns, puffs, pastries, a few cakes). Owner plus 2–4 staff.
**Evidence:** deliberate buffer (E01, E02, High/Med); leftovers often binned (E10, Low); item count and staff are **ASSUMPTION**.

| | |
|---|---|
| **Goal** | Sell out late in the day, not early, and throw little away |
| **How they decide today** | Memory + weekday + a flat "make a bit extra" buffer, decided at closing (inferred as-is) |
| **Pains** | Bins unsold buns and puffs most nights; runs out of popular items on weekends; can't say what waste costs per week |
| **Tools** | Android phone, WhatsApp, UPI QR; maybe a paper register; probably no POS (**ASSUMPTION**) |
| **What would make them adopt** | Under 2 minutes a day; numbers rounded to their trays; a rupee figure they recognise |
| **What would make them quit** | A wrong number on a festival day; anything that needs a login or a laptop |
| **JTBD** | 1, 2, 3 |
| **Risks to validate** | Will they log (H2)? Is waste above ~3% of sales (H1)? |

## PP2. "The mithai shop owner": secondary
**Business:** sweet shop, 20–40 sweets plus namkeen; milk sweets last ~2–3 days (E04); festival spikes; trays refilled through the day (E03).
**Evidence:** shelf life and replenishment (E03, E04, High/Med); festival spikes are an **ASSUMPTION** (strong prior, no source).

| | |
|---|---|
| **Goal** | Enough stock for festival rushes without milk sweets going stale |
| **How they decide** | Batch production a day or two ahead; trays topped up from the back during the day |
| **Pains** | Over-making before festivals; stale milk sweets |
| **Fit for v1** | **Partial.** Daily totals work; intraday replenishment and multi-day carry-over need `shelf_life_days` and are a Later item |

## PP3. "The café / cloud-kitchen manager": secondary
**Business:** café or delivery kitchen with prepared components (gravies, batters, salads); sells through aggregators; has a POS with CSV export (**ASSUMPTION**).
**Evidence:** cloud kitchens lose money on untracked food cost (E07, Low); outlets over-prepare (E02, Med).

| | |
|---|---|
| **Goal** | Prep the right batches for lunch and dinner peaks |
| **Data** | Richest of the three (POS export), so the best fit for CSV ingestion |
| **Fit for v1** | Good for data; items are prep components, not display items, so the item catalogue needs component-level setup |

## PP-X. "The made-to-order home baker": bad fit
**Business:** home kitchen, takes about 4–6 custom cake orders a week through Instagram and WhatsApp (E09); demand is lumpy (E08).
**Why not:** everything is baked to order, so there is no prep decision to forecast. Their problems are orders, pricing and delivery. **Excluded from scope**; recorded so we don't drift into building order management.
