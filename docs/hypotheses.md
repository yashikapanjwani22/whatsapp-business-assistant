# Hypotheses and verdicts

Tested in order. A verdict is only written when there is evidence; each one links to it.
**Since [D1](decision-log.md):** there are no real owners, so H2, H4 and H5 cannot be tested. H1 uses secondary evidence only, and H3 uses backtest plus a SYNTHETIC switchback.

| # | Hypothesis | Planned test | Test now (after D1) | Kill / pivot signal | Status | Verdict + evidence |
|---|---|---|---|---|---|---|
| H1 | Owners feel waste and sell-outs as a real ₹ pain | Interviews + baseline logging | Secondary evidence | Waste < ~3% of sales **and** owners don't care | **Partly supported (thin, secondary)** | Over-prep is common and deliberate (E01: ~75% of 63 Mumbai owners prepare 10–20% extra). No Indian measurement of waste ₹ or of how much owners care. See [synthesis](../research/synthesis.md) |
| H2 | Owners will log daily if it takes < 2 min | Logging compliance in week 1 | **Cannot test** | < 60% days logged | Untested | The simulation assumes a compliance rate as an input and varies it in sensitivity checks; it is not a finding |
| H3 | Forecast + cost model beats gut feel on ₹ lost | Backtest → switchback | Backtest (Stage 2) + SYNTHETIC switchback | No gain over "same weekday last week" | **Supported on BACKTEST (public data); switchback pending** | AutoETS + newsvendor: ₹ lost per item-day 440 → 295 vs the gut-feel proxy (−32.9%, 90% CI ₹ −169 to −120), and −29.7% vs same weekday last week (CI excludes 0). Kill signal not triggered. One French bakery, assumed costs, mechanical owner proxy. See [backtest-results.md](backtest-results.md) |
| H4 | Owners follow the prep list | Follow rate in treatment days | **Cannot test** | Low follow rate | Untested | Simulated follow rate is an input |
| H5 | Someone would pay | Van Westendorp at pilot end | **Cannot test**; desk pricing only | No willingness to pay | Untested | Price-vs-saving maths in [market-sizing.md §5](../research/market-sizing.md) |

## Early signals from desk research (not verdicts)
- **H1:** Waste rates differ by 10× or more across business types and sizes (1.5% of production in small Swedish bakeries up to ~35% of baked goods in Germany; S15, S16). There is no Indian food-service figure (S14).
- **H5:** A ₹500/month price only works if the saving is about ₹1,500+/month (market-sizing §5).
