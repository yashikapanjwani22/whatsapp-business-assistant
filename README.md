# Prepwise

**Tells a bakery, café, sweet shop or cloud kitchen how much of each item to prepare tomorrow, so it wastes less and sells out less.**

> **Status (Dec 2026): Stages 1–7 done; Stage 8 (UAT and the SYNTHETIC baseline) nearly done.** Built and running: research, public-data backtest, requirements and BA documents, database, nightly pipeline, owner and admin views. Next: Stage 9, the SYNTHETIC switchback replay. Details in the [progress log](docs/progress-log.md).
> **Honesty note:** this project has **no real pilot businesses** ([decision D1](docs/decision-log.md)). Discovery uses public secondary evidence, the personas are labelled proto-personas, and the experiment is a **SYNTHETIC** switchback on a public dataset. Every number is labelled **BACKTEST (public data)** or **SYNTHETIC**.
> **Live demo:** [prepwise.streamlit.app](https://prepwise.streamlit.app) · [owner view (DEMO bakery)](https://prepwise.streamlit.app/?demo=1) · [admin view (DEMO only)](https://prepwise.streamlit.app/?page=admin&demo=1). The app sleeps when unused; the first visit can take about a minute to wake it.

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
The owner and admin views are live at the demo links above. Backtest charts (BACKTEST, public data):

![₹ lost per item-day by method](docs/img/backtest_money_lost_by_method.png)

*More screenshots (owner prep list, weekly report, Power BI pages) come with the case study in Stage 12.*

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
| PRD · prioritisation (RICE) · metrics · wireframes | [PRD](docs/PRD.md) · [prioritisation](docs/prioritization.md) · [metrics](docs/metrics.md) · [wireframes](docs/wireframes.md) |
| BA documents | [BRD](docs/ba/BRD.md) · [FRD](docs/ba/FRD.md) · [user stories](docs/ba/user-stories.md) · [process as-is](docs/ba/process-as-is.md) / [to-be](docs/ba/process-to-be.md) · [stakeholders](docs/ba/stakeholder-map.md) · [RACI](docs/ba/RACI.md) · [gap analysis](docs/ba/gap-analysis.md) · [Jira import](docs/ba/jira-setup.md) |
| UAT plan and results | [docs/ba/UAT-plan.md](docs/ba/UAT-plan.md) |
| Experiment design (pre-registered, SYNTHETIC) | [docs/experiment-design.md](docs/experiment-design.md) |
| Iteration log | [docs/iteration-log.md](docs/iteration-log.md) |
| Owner SOP (English / Hindi) · onboarding runbook | [SOP](docs/sop-owner.md) · [runbook](docs/runbook-onboarding.md) |
| Setup and deployment | [docs/setup.md](docs/setup.md) |
| Case study, executive summary | *Stage 12* |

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
src/prepwise/        Python package: costs (₹ metric), newsvendor, demand (censoring), models, backtest,
                     nightly pipeline, onboarding, Streamlit views (ui/), weekly report, synthetic replay, CLI
streamlit_app.py     entry point for Streamlit Community Cloud
tests/               pytest suite (coverage gate 80%)
research/            desk research, sources, recruitment kit, interview guide, interview notes
docs/                progress log, decisions, PRD, metrics, experiment design, SOP; docs/ba: BA documents
supabase/migrations/ SQL migrations: schema, row-level security, views
notebooks/           backtest and experiment notebooks (Stages 2, 10)
dashboards/          Power BI and Excel kits (Stage 9)
data/                local-only data (git-ignored)
```

## 8. Design choices
Each is explained in the [decision log](docs/decision-log.md) and the [PRD](docs/PRD.md).
- **Censored demand:** when an item sells out, sales understate demand; the sell-out time is used to estimate what would have sold.
- **₹ over accuracy:** models are judged on ₹ lost (waste plus missed sales), not forecast error alone.
- **Newsvendor quantities:** the prep quantity balances the cost of leftovers against the cost of selling out, per item.
- **Google Sheets as the input:** owners already know it, so there is no app to install.
- **Switchback test:** days alternate between Prepwise and the owner's usual numbers, so one business can be its own control.
- **Privacy in the database:** owners see only their own rows through row-level security; owners are referred to by code only.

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
Supabase, a Google service account, Brevo, Streamlit Community Cloud and GitHub Actions secrets, step by step: [docs/setup.md](docs/setup.md).

## 11. Privacy and honesty
- **Real vs backtest vs synthetic:** every file and chart says which it is. Synthetic data never enters pilot metrics.
- **Research:** every market number is cited in [research/sources.csv](research/sources.csv) or marked as an assumption. **No interviews were run.** Discovery is secondary research, and the personas are labelled assumption-based proto-personas.
- **No real users:** there is no live pilot. Owner behaviour (logging, following the list, paying) is **untested**; the simulation treats it as stated inputs, not findings.
- **If a real pilot starts later:** the recruitment kit and [consent note](research/recruitment/consent-note.md) are ready.

## 12. Limitations and next
*End of project.*

## 13. Licence
Code: MIT ([LICENSE](LICENSE)). Data: public datasets keep their own licences (listed in `research/sources.csv`); pilot data is not published.
