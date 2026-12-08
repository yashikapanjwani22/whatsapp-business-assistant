# Competitor teardown: Prepwise

*Desk research, 9 Dec 2026, from public pages and software-listing sites (`[Sxx]` → `research/sources.csv`). Listing-site prices are often stale or conflicting; each is marked. Next step: book free demos of Petpooja and Vyapar and confirm the "prep quantity" gap first-hand.*

## The real incumbent: gut feel + paper/WhatsApp
For a single-outlet bakery or sweet shop, the main "competitor" is the owner's memory, a notebook and a phone call to the baker. It is free and needs no data entry, and it already works "well enough". Prepwise has to beat it on ₹ saved **and** fit in under 2 minutes a day. If it can't do both, the owner stays with gut feel (see H2, H3).

## Landscape
| Tool | What it does | Price (public, as found) | Who it serves | Forecasts *tomorrow's prep per item*? |
|---|---|---|---|---|
| **Petpooja** (India) | Restaurant POS: billing, menu, inventory, recipes, aggregator integrations, 90+ reports | POS Core ~₹12,000 + GST [S18]; estimates ₹3k–12k [S19] | Restaurants, cafés, QSR, cloud kitchens | No evidence found. Inventory is stock tracking, not prep forecasting |
| **Restroworks** (ex-Posist, India) | Enterprise restaurant POS + back office, purchasing | On request [S23] | Multi-outlet chains | Not found for small outlets; aimed at chains |
| **Gofrugal** (India) | Retail/restaurant ERP + POS | ~USD 7/user/month (comparison listing, low confidence) [S24] | Retail, restaurants, distributors | Not found |
| **Vyapar** (India) | GST billing, stock, accounting app for small shops | Free basic; paid ~₹700–4,400/yr (conflicting) [S20] | Small traders, shops | No. Records stock; doesn't recommend quantities |
| **Lineup.ai** (US) | AI sales + item demand forecasting, labour planning; uses weather/events | from USD 79–149 per location/month [S21] | US restaurants with POS | Yes, but needs POS integration; USD pricing, US focus |
| **5-Out** (US) | Sales forecasting, prep, purchasing, labour | ~USD 100/location/month or on request [S22] | US restaurant groups | Yes; same caveats |
| **Foodforecast** (Germany) | AI bakery production forecasting via ERP/POS | Not public [S26] | European bakery chains | Yes; enterprise, needs ERP/POS |
| **Afresh** (US) | Forecasts and production plans for grocery in-store bakeries | Not public [S25] | Grocery chains | Yes; enterprise |

## Gap
1. **Indian tools record; they don't recommend.** The affordable Indian POS/billing tools we found track sales and stock. None publicly offers "make N of item X tomorrow" for a single outlet. *(To confirm in demos; absence of evidence is not evidence of absence.)*
2. **Tools that do recommend are priced and built for chains abroad.** They cost USD 79–149 per location per month and assume a POS integration and clean history. Indian single outlets often have neither.
3. **Nobody prices waste and sell-outs in ₹.** Tools report accuracy or stock levels. Prepwise reports ₹ lost (waste at cost minus salvage, plus lost margin from sell-outs), which is the number an owner feels.
4. **Input friction.** Prepwise works from a Google Sheet or a POS CSV, with no new hardware and no login. Competitors assume the owner already lives in their POS.

## Threats and how Prepwise answers them
| Threat | Response |
|---|---|
| Petpooja or another POS adds a "suggested prep" feature | Then POS users are a channel, not a market: partner/integrate (see GTM). Our niche is non-POS outlets plus the ₹ framing |
| Owners won't log daily | H2 kill signal; simplify to 2 fields, or ingest POS CSV only |
| Gut feel is already near optimal | H3: if Prepwise can't beat "same weekday last week", the value is visibility and the habit, and we say so |
| Low willingness to pay | H5: test a price tied to measured savings, or a free tool sold through bakery-ingredient suppliers |

## Open questions for demos and interviews
- Does Petpooja's inventory module suggest production quantities for bakery items? (Book a demo.)
- How many target owners already have a POS with CSV export vs paper only? (Recruitment funnel field.)
- Do owners think of leftovers in ₹ or in "pieces"? (Interview guide, section 4.)
