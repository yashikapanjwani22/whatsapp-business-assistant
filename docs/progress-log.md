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
