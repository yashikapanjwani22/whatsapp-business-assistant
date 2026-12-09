# Discovery synthesis

> **Evidence base: SECONDARY ONLY (thin).** No first-hand interviews ([D1](../docs/decision-log.md)). Built from the [secondary evidence log](secondary-evidence.md) (E01–E13). Each theme lists its evidence and its strength. Anything without evidence is marked **ASSUMPTION**.

## Themes (affinity clusters)
### T1. Over-prep is a deliberate buffer, not an accident
Most surveyed Mumbai restaurant owners prepare 10–20% extra on purpose (E01). Analysts say small outlets are the ones most likely to over-prepare (E02).
**Implication:** owners already trade waste against sell-outs. They just do it with one flat buffer for every item. The newsvendor model does the same trade-off *per item*: a big buffer for high-margin, cheap-to-waste items and a small one for expensive, short-life items. The pitch becomes "the right buffer for each item", not "stop over-preparing".

### T2. Leftovers mostly lose their value
Bread is often binned rather than discounted, to protect a freshness image (E10, low strength, non-India). Few owners have a formal leftover policy (E01).
**Implication:** salvage value varies by item and by owner (bin, discount, staff meal). It has to be a per-item setting (`salvage_value`), and the default should be 0, the conservative choice.

### T3. Shelf life and replenishment differ by segment
Milk sweets last about 2–3 days (E04), so a sweet shop's leftovers aren't all waste the next morning. Sweet shops swap trays several times a day (E03), so "how much to make" is several decisions a day, not one evening decision.
**Implication:** v1 targets **one daily prep decision for items with ≤1 day of shelf life** (bakery breads, buns, puffs, pastries, cooked food). For items lasting more than one day, the model must carry yesterday's leftover forward (`shelf_life_days`). Intraday replenishment is **Out of scope (Later)**.

### T4. Made-to-order businesses have no prep problem
Home bakers take a handful of orders a week and their demand is lumpy (E08, E09). They bake to order, so there is nothing to forecast.
**Implication:** exclude them (bad-fit persona). This narrows SAM: see [market-sizing.md](market-sizing.md), assumption A3.

### T5. Owners don't see waste in rupees
Vendors claim waste goes unnoticed without weekly cost tracking (E07, low strength). India has no representative waste data at all (E12).
**Implication:** even if the model doesn't beat a simple baseline (H3 fails), a weekly ₹ waste and lost-sales report could be the value on its own. Test this in the synthetic pilot by comparing the "report only" and "report + recommendation" effects. Owner reaction can't be tested.

### T6. Tools exist, but not for this segment
Affordable Indian tools record stock. Tools that recommend quantities target chains abroad (E13, E02).
**Implication:** the gap in [competitors.md](competitors.md) holds. Demos are still not done.

## JTBD statements
1. *When I close the shop each evening, I want to know how much of each item to make tomorrow, so I don't throw money away and don't send customers away empty-handed.* (T1, T5)
2. *When a busy day is coming (weekend, festival), I want to make more of the right items, not more of everything, so the extra effort turns into sales.* (T1, T3)
3. *When I look back at the week, I want to see in rupees what leftovers and sell-outs cost me, so I know whether my planning is working.* (T5)

## As-is process (inferred, ASSUMPTION; to be drawn as BPMN in Stage 4)
1. Around closing, the owner looks at what's left on the trays (no written record in many cases).
2. They decide tomorrow's quantities from memory, the day of the week and upcoming events, adding a flat buffer (T1).
3. They tell the baker or kitchen staff verbally or on WhatsApp.
4. Next day, the staff prepare. If something sells out early, there's usually no same-day top-up (except sweet shops, T3).
5. At closing, leftovers are binned, discounted, given to staff or kept (if shelf life allows) (T2).
6. Nothing is recorded, so the next decision starts from memory again.

## Quantified pains (secondary; ranges, not Indian outlet measurements)
| Pain | Number | Source | Strength |
|---|---|---|---|
| Deliberate over-prep | 10–20% extra, ~75% of owners | E01 | High (Mumbai restaurants) |
| Bakery losses | 1.5% (small) to 20% (large) of production | E11 | High, Sweden |
| Cake wastage | ~25% | E06 | Low, one firm |
| Lost sales from sell-outs | **No public figure found** | — | — |

## Surprises
- Sweet shops replenish during the day (E03). A single evening list may not fit them; the bakery segment fits better.
- Regulation on loose-sweet labelling was rolled back (E05), so dates on trays can't be relied on as a data source.

## Open assumptions (cannot be closed without real owners)
- A1 waste % for Indian small outlets · H2 owners will log daily · H4 owners follow the list · H5 willingness to pay · how owners think about leftovers (₹ or pieces).

## Decision: **ADJUST**, then build
- **Target:** single-outlet bakeries and cafés with daily perishable items (shelf life ≤ 1 day, plus carry-over for 2–3-day items). Sweet shops are a secondary segment. Made-to-order home bakers are out.
- **Why not pivot:** the secondary evidence supports the problem (T1, T5) and no other segment shows a clearer pain.
- **Why not "build as is":** the evidence is thin and secondary, intraday replenishment is out of v1, and H2/H4/H5 stay untested. Every claim in the case study must say so.
