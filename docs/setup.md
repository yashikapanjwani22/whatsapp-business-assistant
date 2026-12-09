# Infrastructure setup

Every service is on a free tier, and each has its own Prepwise project, separate from any other project on the same accounts. **No secret is written here.** Secrets live only in the git-ignored `.env` and, from Stage 6, in GitHub Actions secrets.

| Service | Resource | Status | Used from |
|---|---|---|---|
| Supabase (Free) | Project `prepwise`, South Asia (Mumbai) `ap-south-1`. RLS on new tables turned on at creation | ✅ Stage 5 | Stage 5 migrations, Stage 6 pipeline |
| Google Cloud (no billing) | Project `prepwise-517210`; Sheets API + Drive API enabled | ✅ Stage 5 | Stage 6 |
| Google service account | `prepwise-sheets@prepwise-517210.iam.gserviceaccount.com`, **no project roles** (it can open only Sheets shared with it); one JSON key | ✅ Stage 5 | Stage 6 |
| Brevo (Free, 300 emails/day) | API key + verified sender | ⏳ Stage 6 | Prep-list and report emails |
| GitHub Actions secrets | `PREPWISE_DATABASE_URL`, `PREPWISE_GOOGLE_SERVICE_ACCOUNT_JSON`, `PREPWISE_BREVO_API_KEY`, `PREPWISE_BREVO_SENDER_EMAIL`, `PREPWISE_ADMIN_EMAIL` | ⏳ Stage 6 | Nightly workflow |
| Streamlit Community Cloud | App linked to this GitHub repo | ⏳ Stage 7 | Owner and admin views |

## Choices
- **Session pooler** (`*.pooler.supabase.com:5432`), not the direct connection: the direct host is IPv6-only, and GitHub-hosted runners have no IPv6. Connections also set `prepare_threshold=None`, so switching to the transaction pooler (port 6543) later is safe.
- **Service-account key** rather than workload identity federation: federation needs a GCP-side setup per runner and is overkill at ₹0 scale. The key is least-privilege (no project roles) and can be rotated in a minute: IAM → Service accounts → Keys.
- **Database password:** letters and digits only, so the URI needs no encoding.

## Database
- Migrations: `supabase/migrations/NNNN_name.sql`, applied by `prepwise migrate` (each in its own transaction; `--dry-run` lists pending). The `schema_migrations` ledger stores a checksum per file. Editing an applied file is refused, so changes go in a new migration.
- Applied on Supabase on 2026-12-09: 0001 schema (14 tables), 0002 RLS + owner role, 0003 `core_item_day` view. RLS is on for all 15 tables, including the ledger. `anon`/`authenticated` can't read any table.
- Privacy model: [D3](decision-log.md#d3--2026-12-09--how-the-database-enforces-privacy-and-small-additions-to-the-data-model).
- Database tests: `PREPWISE_TEST_DATABASE_URL=… pytest -m db`. Each test builds a throwaway schema inside a transaction that is rolled back, so it is safe to run against Supabase. CI runs them on a Postgres 17 container.

## Checking the setup
```
prepwise check-config          # which services are configured
prepwise check-config --live   # actually connects; exits 1 if any configured service fails
```
Output shows the Postgres version and the service account's email, never a secret.

## Rotating a secret
1. Create the new value: Supabase → Database → Reset password, or GCP → service account → Keys → Add key.
2. Update `.env` and, from Stage 6, the GitHub secret.
3. Run `prepwise check-config --live`.
4. Delete the old Google key in GCP.
