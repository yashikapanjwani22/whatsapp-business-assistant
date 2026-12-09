# Jira setup: import the backlog and plan 2-week sprints

[jira-import.csv](jira-import.csv) holds 7 epics and 24 stories (84 points). It is generated from [user-stories.md](user-stories.md) by `python scripts/build_jira_csv.py`, and a test fails if the two drift apart.

## 1. Create the site and project (free)
1. Sign up at atlassian.com → **Jira** → Free plan (up to 10 users, no card).
2. **Create project** → template **Scrum** → **Team-managed** → name `Prepwise`, key `PREP`.
3. Project settings → **Features** → make sure **Sprints**, **Backlog** and **Estimation** are on.

## 2. Import the CSV
1. ⚙ (top right) → **System** → **External system import** → **CSV**. You need to be the site admin, which you are on your own free site. In team-managed projects you can also use: backlog → ••• → **Import work items**.
2. Upload `docs/ba/jira-import.csv`. Under **Advanced**: encoding **UTF-8**, delimiter **comma**.
3. Choose the project **Prepwise (PREP)**.
4. Map the fields:

| CSV column | Jira field |
|---|---|
| Issue ID | Issue ID |
| Parent ID | Parent (links each story to its epic) |
| Issue Type | Issue Type |
| Summary | Summary |
| Description | Description |
| Priority | Priority |
| Story Points | **Story point estimate** (team-managed) or **Story Points** (company-managed) |
| Labels (both columns) | Labels |

5. Map values if asked: Issue Type Epic → Epic, Story → Story; Priority High/Medium/Low → the same.
6. Run the import, then check: 31 issues, each story under its epic, labels `prepwise` + `must`/`should`/`could`.

*If the parent links don't import* (older importers): import once, then in the backlog select each epic's stories → **Edit** → **Parent** → pick the epic. It takes about 2 minutes.

## 3. Sprint plan (2-week sprints)
Velocity assumption: about 18 points per sprint for one person working part-time. Stages refer to the project plan.

| Sprint | Stage | Goal | Stories | Points |
|---|---|---|---|---|
| 1 | 5: Accounts & infra | A business can be onboarded, with its Sheet and link | US-1, US-2, US-3, US-15, US-21 | 16 |
| 2 | 6: Pipeline (ingest) | Logs flow from the Sheet into Postgres, reliably | US-4, US-5, US-14, US-16 | 18 |
| 3 | 6: Pipeline (recommend) | Correct quantities reach the owner every night | US-6, US-7, US-9, US-10, US-17 | 19 |
| 4 | 7: Owner views | The owner sees, prints, overrides and gets the weekly ₹ | US-8, US-11, US-12, US-13, US-19 | 18 |
| 5 | 7: Admin & demo | Operator view, export, feedback, public demo | US-18, US-20, US-22, US-23, US-24 | 13 |

To set it up: backlog → **Create sprint** (×5), drag in the stories above, then **Start sprint** with a 2-week duration. The sprint goals are the "Goal" column.

## 4. Board columns
To do → In progress → In review (PR open) → UAT → Done. *UAT* means the story's TC-x.y checks pass ([UAT plan](UAT-plan.md), Stage 8).

## 5. Screenshot for the portfolio
After the import, take a screenshot of the backlog with the epics panel open and save it as `docs/ba/img/jira-backlog.png`.
