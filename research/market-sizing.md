# Market sizing: Prepwise (India)

*Desk research, 9 Dec 2026. Every number is either cited (`[Sxx]` → `research/sources.csv`) or marked **ASSUMPTION** with its reasoning. This is a first pass to decide whether the problem is big enough to pilot. Interviews and the pilot will replace the assumptions.*

## TL;DR
| Level | Definition | Base estimate | Confidence |
|---|---|---|---|
| Value at stake | Food prepared but not sold across Indian food service, at sales value | **₹11,000–28,000 crore / year** | Low (waste % is an assumption) |
| TAM | All single-outlet perishable makers in India × assumed price | **~5.8 lakh outlets → ~₹350 crore / year** | Low |
| SAM | Top-8-metro outlets that already use a smartphone/Sheets/POS for records | **~86,000 outlets → ~₹52 crore / year** | Low |
| SOM (3 yrs) | Founder-led sales in 1–2 cities | **500 outlets → ~₹30 lakh / year** | Assumption |

**So what:** the per-outlet saving, not the market, is the real constraint. At an assumed ₹500/month price, a small bakery must save about ₹1,800/month for a clear 3–4× return (see "Per-outlet value"). The pilot has to show savings of that size in ₹, or the business case fails no matter how large the TAM is. H5 (willingness to pay) is therefore at least as risky as H3 (does the model work).

## 1. What the public data says
- **Food services in India:** ₹5,69,487 crore in FY24, projected ₹7,76,511 crore by FY28 (8.1% CAGR) [S01]. The unorganised segment was 56.2% of the market in FY24 [S02].
- **Outlets:** No national outlet count was found in press coverage of the NRAI report. City counts exist: Delhi 1,20,419 restaurants [S04]; Hyderabad 74,807 [S03]. NRAI says it represents 5 lakh+ restaurants [S05]; that is a membership claim, not a census.
- **All food businesses:** FSSAI reported ~46 lakh active licences and registrations in Aug 2021 [S06]. This covers every food business type (traders, manufacturers, hawkers), so it is an upper bound only.
- **Bakery:** The India bakery *market* is about USD 15 bn (2025) [S07, S08], but that figure is mostly packaged and industrial bakery. It does not tell us how many neighbourhood bakeries exist. Outlet counts disagree a lot: ~1,26,000 small or unorganised operations [S09] against 85,000+ units [S10]. Unorganised producers make roughly 55–60% of bakery tonnage [S11].
- **Sweet shops, cloud kitchens, tiffin services:** no reliable public figure found.

## 2. Food-waste context
- Globally, 1.05 bn tonnes of food were wasted in 2022 (132 kg per person). Food service produced 28% of it [S12].
- India: household waste is about 55 kg per person per year (secondary source citing UNEP; to verify) [S13]. **No reliable public figure was found for food-service waste in India.** The UN report itself says India needs representative national studies [S14].
- Bakeries outside India: bread losses were about 1.5% of production in small Swedish bakeries and up to 20% in large ones [S15]. In Germany about 35% of baked goods are wasted, and roughly a third of that is unsold surplus [S16]. Irish EPA guidance names over-production as the main avoidable bakery waste [S17].
- **Takeaway:** waste rates vary 10× by business type and size. We cannot assume a waste % for Indian outlets, so baseline logging in the pilot is essential. It is also the test for H1: if waste is under about 3% of sales and the owner doesn't care, we pivot.

## 3. Top-down: value at stake
```
Value at stake = food-service sales × avoidable over-prep waste (% of sales)
               = ₹5,69,487 cr [S01] × 2–5% (ASSUMPTION A1)
               ≈ ₹11,400 – 28,500 crore / year (at sales value)
```
**A1 (2–5%)**: the low end is just above the small-bakery figure in [S15]. The high end allows for perishables with a one-day shelf life (sweets, cooked food) and no day-old channel. The interviews and baseline logging will test this.
This is the size of the *problem*, not revenue Prepwise could capture.

## 4. Bottom-up: TAM / SAM / SOM
| Input | Base | Low | High | Basis |
|---|---|---|---|---|
| Small bakery operations | 1,26,000 | 85,000 | 1,26,000 | [S09], [S10]. The older "10 lakh" figure has no date or source, so it isn't used |
| Food-service outlets, national | 15 lakh | 5 lakh | 25 lakh | **ASSUMPTION A2.** Floor = NRAI's 5 lakh+ [S05]. Two cities alone have ~1.95 lakh [S03, S04]. Ceiling well below 46 lakh FBOs [S06] |
| Share that are single-outlet perishable makers (café, sweet shop, cloud kitchen, tiffin, mithai) | 30% | 20% | 40% | **ASSUMPTION A3** |
| Price per outlet per year | ₹6,000 (₹500/mo) | ₹3,600 | ₹12,000 | **ASSUMPTION A4.** Above Vyapar's paid tiers (~₹700–4,400/yr) [S20], near Petpooja Core (~₹12,000) [S18]; far below US tools at USD 79–149 per location per month [S21] |
| Metro share of target outlets | 30% | 20% | 40% | **ASSUMPTION A5** |
| Digitally ready (records on phone, Sheets or POS) | 50% | 30% | 70% | **ASSUMPTION A6.** Tested by H2 (will owners log?) |

**TAM** = (bakeries + outlets × A3) × A4
Base: (1,26,000 + 15,00,000 × 30%) = **5,76,000 outlets** × ₹6,000 = **₹345.6 crore/yr**
Low: (85,000 + 1,00,000) × ₹3,600 = ₹66.6 crore. High: (1,26,000 + 10,00,000) × ₹12,000 = ₹1,351 crore.

**SAM** = TAM outlets × A5 × A6 = 5,76,000 × 30% × 50% = **86,400 outlets** × ₹6,000 = **₹51.8 crore/yr**

**SOM (3 years)** = **500 paying outlets** (ASSUMPTION A7: founder-led sales plus a few supplier/POS-reseller partners in 1–2 cities, about 0.6% of SAM) × ₹6,000 = **₹30 lakh/yr**. The GTM plan (Stage 11) will replace this with a funnel built from real pilot conversion.

## 5. Per-outlet value (does the price make sense?)
Illustrative small bakery. **All inputs are ASSUMPTIONS until the pilot measures them.**
| Input | Value |
|---|---|
| Daily sales | ₹15,000 |
| Open days / month | 30 |
| Over-prep waste, % of sales value | 4% → ₹18,000/month at sales value |
| Unit cost as % of price | 40% → waste at cost ≈ **₹7,200/month** |
| Prepwise cuts waste cost by | 25% → **₹1,800/month saved** (sell-out gains not counted) |
| Price | ₹500/month → **~3.6× return** |

If waste is only 1.5% (the small Swedish bakery figure [S15]), the saving drops to about ₹675/month and a ₹500 price is a hard sell. **Decision:** the pilot must measure waste ₹ *and* lost-sales ₹ at baseline. Pricing (Stage 11) must be set from measured savings, not from this table.

## 6. Biggest uncertainties → how we resolve them
| Uncertainty | Resolved by |
|---|---|
| A1/real waste % in Indian small outlets | Baseline logging (Stage 8), interviews (R3 data questions) |
| A2 national outlet count | Full NRAI IFSR 2024 PDF (paid). Accept the range until then |
| A6 digital readiness | Recruitment funnel: share of contacted owners who already record sales |
| A4 price | Van Westendorp questions at pilot end (H5) |
