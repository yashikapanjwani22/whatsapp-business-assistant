# Prepwise

**Tells a bakery, café, sweet shop or cloud kitchen how much of each item to prepare tomorrow, so it wastes less and sells out less.**

> **Status (Dec 2026): Stages 1–3 done; Stage 2 backtest complete.** Next: Stage 4, requirements.
> **Honesty note:** this project has **no real pilot businesses** ([decision D1](docs/decision-log.md)). Discovery uses public secondary evidence, the personas are labelled proto-personas, and the experiment will be a **SYNTHETIC** switchback on a public dataset. Every number is labelled **BACKTEST (public data)** or **SYNTHETIC**. Live demo link: *coming in Stage 7.*

---

## 1. Headline results
*Empty until there is data. It will hold BACKTEST (public data) and SYNTHETIC switchback numbers, each labelled. There are no real pilot numbers ([D1](docs/decision-log.md)).*

| Metric | Gut-feel proxy | With Prepwise (AutoETS + newsvendor) | Change (90% CI) | Source |
|---|---|---|---|---|
| ₹ lost per item-day | 440 | 295 | −32.9% (₹ −169 to −120) | **BACKTEST (public data)**, [results](docs/backtest-results.md) |
| Waste, % of demand units | 27.7% | 18.2% | −9.5 pts | BACKTEST (public data) |
| Forecast error (WAPE) | 36.5% | 25.5% | −11 pts | BACKTEST (public data) |

*One French bakery, 30 items, 182-day test window; costs assumed; the "gut feel" is a mechanical proxy (last week + 15%), so real-owner gains would be smaller. SYNTHETIC switchback results will be added in Stage 9.*

## 2. Problem and who it's for
Small food businesses decide tomorrow's quantities by gut feel. Over-prep becomes waste, because perishables can't be sold the next day. Under-prep means sold-out items and lost sales. India's food-service market is about ₹5.7 lakh crore (FY24) and 56% of it is unorganised ([research/market-sizing.md](research/market-sizing.md)). Reliable public figures on food-service waste in India don't exist, so the pilot measures it directly.

**Primary user:** owner or manager of a single outlet making 5–30 perishable items a day, recording sales on paper, in Excel/Sheets or in a basic POS.

## 3. How it works
```mermaid
flowchart LR
    A[Owner fills Google Sheet<br/>made · left over · sold-out time] --> B[Nightly pipeline<br/>GitHub Actions]
    B --> C[(Postgres<br/>Supabase)]
    C --> D[Demand estimate<br/>corrects for sell-outs]
    D --> E[Forecast<br/>baselines · ETS · LightGBM]
    E --> F[Newsvendor quantity<br/>₹ cost of waste vs sell-out]
    F --> G[Tomorrow's prep list<br/>Sheet · email · WhatsApp link]
    G --> A
```

## 4. Screenshots
*Stage 7+: owner prep list, weekly report, Power BI pages, process maps.*

## 5. Documents
| Area | Link |
|---|---|
| Progress log | [docs/progress-log.md](docs/progress-log.md) |
| Hypotheses and verdicts | [docs/hypotheses.md](docs/hypotheses.md) |
| Decision log | [docs/decision-log.md](docs/decision-log.md) |
| Discovery synthesis (secondary) | [research/synthesis.md](research/synthesis.md) |
| Proto-personas | [research/personas.md](research/personas.md) |
| Secondary evidence log | [research/secondary-evidence.md](research/secondary-evidence.md) |
| Backtest results (BACKTEST, public data) | [docs/backtest-results.md](docs/backtest-results.md) · [notebook](notebooks/01_backtest.ipynb) |
| Market sizing | [research/market-sizing.md](research/market-sizing.md) |
| Competitors | [research/competitors.md](research/competitors.md) |
| Sources | [research/sources.csv](research/sources.csv) |
| Interview guide | [research/interview-guide.md](research/interview-guide.md) |
| Recruitment kit | [research/recruitment/](research/recruitment/README.md) |
| Case study, executive summary, PRD, BRD, experiment design, metrics, iteration log | *later stages* |

## 6. Stack (all free tier, ₹0)
| Need | Tool | Why |
|---|---|---|
| Language | Python 3.12+, pydantic, typer | Typed, validated at every boundary |
| Database | Supabase Postgres (free) | Real Postgres with row-level security |
| Owner input | Google Sheets + Sheets API | Owners already know it; logging in under 2 min |
| Pipeline + CI | GitHub Actions | Free scheduled jobs and CI |
| Owner/admin views | Streamlit Community Cloud | Phone-friendly, fast to build |
| Email | Brevo free plan | ~300 emails/day |
| Dashboards | Power BI Desktop, Excel | Most-requested PA/BA tools in India |
| Backlog | Jira Free | Sprint board from the user stories |

## 7. Repository layout
```
src/prepwise/        Python package: costs (₹ metric), newsvendor, demand (censoring), models, backtest, CLI
tests/               pytest suite (coverage gate 80%)
research/            desk research, sources, recruitment kit, interview guide, interview notes
docs/                progress log, hypotheses; later PRD, BA artifacts, metrics, experiment design
supabase/migrations/ SQL migrations (Stage 5)
notebooks/           backtest and experiment notebooks (Stages 2, 10)
dashboards/          Power BI and Excel kits (Stage 9)
app/                 Streamlit owner and admin views (Stage 7)
data/                local-only data (git-ignored)
```

## 8. Design choices
*Filled in as the decisions are made: censored demand, a ₹ metric over accuracy, newsvendor quantities, a switchback test, the concierge MVP, Sheets over a custom UI, product analytics in SQL.*

## 9. Run it locally
Prerequisites: Python 3.12+, Git.

**Windows PowerShell**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
pre-commit install
pytest
prepwise check-config
```
**bash**
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
pre-commit install
pytest
prepwise check-config
```

## 10. Deploy
*Stage 5: Supabase, Google service account + Sheet template, Streamlit Community Cloud, GitHub Actions secrets, Brevo sender.*

## 11. Privacy and honesty
- **Real vs backtest vs synthetic:** every file and chart says which it is. Synthetic data never enters pilot metrics.
- **Research:** every market number is cited in [research/sources.csv](research/sources.csv) or marked as an assumption. **No interviews were run.** Discovery is secondary research, and the personas are labelled assumption-based proto-personas.
- **No real users:** there is no live pilot. Owner behaviour (logging, following the list, paying) is **untested**; the simulation treats it as stated inputs, not findings.
- **If a real pilot starts later:** the recruitment kit and [consent note](research/recruitment/consent-note.md) are ready.

## 12. Limitations and next
*End of project.*

## 13. Licence
Code: MIT ([LICENSE](LICENSE)). Data: public datasets keep their own licences (listed in `research/sources.csv`); pilot data is not published.
