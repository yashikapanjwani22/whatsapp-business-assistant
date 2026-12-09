-- 0002 · Row-level security (NFR-4, BR-7).
--
-- Model:
-- * The pipeline and the admin view connect server-side as the table owner and see all rows.
-- * The owner view runs each request as role `prepwise_owner_view` with the secret link token
--   in the transaction setting `prepwise.owner_token`. Policies resolve the token to one
--   business; a missing or wrong token sees nothing.
-- * Supabase's API roles (anon, authenticated) get no access at all.

-- RLS on every table.
alter table businesses             enable row level security;
alter table items                  enable row level security;
alter table business_days          enable row level security;
alter table daily_logs             enable row level security;
alter table demand_estimates       enable row level security;
alter table calendar               enable row level security;
alter table pipeline_runs          enable row level security;
alter table forecasts              enable row level security;
alter table recommendations        enable row level security;
alter table experiment_assignments enable row level security;
alter table overrides              enable row level security;
alter table events                 enable row level security;
alter table feedback               enable row level security;
alter table checkins               enable row level security;

-- Supabase's Data API roles: nothing. (Skipped on plain Postgres, where they don't exist.)
do $$
declare
    r text;
begin
    foreach r in array array['anon', 'authenticated'] loop
        if exists (select 1 from pg_roles where rolname = r) then
            execute format('revoke all on all tables in schema %I from %I', current_schema(), r);
            execute format('revoke all on all functions in schema %I from %I', current_schema(), r);
        end if;
    end loop;
end;
$$;

-- The owner-view role: no login; the app switches to it with SET LOCAL ROLE.
do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'prepwise_owner_view') then
        create role prepwise_owner_view nologin noinherit;
    end if;
    -- Let the connecting role switch into it (PG16+ needs an explicit grant).
    execute format('grant prepwise_owner_view to %I', current_user);
end;
$$;

-- Which business does this request belong to? Null unless a valid token is set.
create function current_business_id() returns uuid
language sql
stable
security definer
set search_path from current
as $$
    select b.id
    from businesses as b
    where b.owner_link_token_hash = encode(
        sha256(convert_to(nullif(current_setting('prepwise.owner_token', true), ''), 'UTF8')),
        'hex'
    )
$$;
revoke all on function current_business_id() from public;

do $$
begin
    execute format('grant usage on schema %I to prepwise_owner_view', current_schema());
end;
$$;
grant execute on function current_business_id() to prepwise_owner_view;

-- What the owner view may read and write.
grant select on businesses, items, business_days, daily_logs, demand_estimates, calendar,
                forecasts, recommendations, experiment_assignments, overrides, events, feedback
    to prepwise_owner_view;
grant insert on overrides, events, feedback to prepwise_owner_view;
-- Not granted at all: pipeline_runs, checkins (operator-only).

create policy owner_reads_own_business on businesses for select to prepwise_owner_view
    using (id = current_business_id());

create policy owner_reads_own_items on items for select to prepwise_owner_view
    using (business_id = current_business_id());
create policy owner_reads_own_days on business_days for select to prepwise_owner_view
    using (business_id = current_business_id());
create policy owner_reads_own_logs on daily_logs for select to prepwise_owner_view
    using (business_id = current_business_id());
create policy owner_reads_own_arms on experiment_assignments for select to prepwise_owner_view
    using (business_id = current_business_id());

create policy owner_reads_own_events on events for select to prepwise_owner_view
    using (business_id = current_business_id());
create policy owner_adds_own_events on events for insert to prepwise_owner_view
    with check (business_id = current_business_id());
create policy owner_reads_own_feedback on feedback for select to prepwise_owner_view
    using (business_id = current_business_id());
create policy owner_adds_own_feedback on feedback for insert to prepwise_owner_view
    with check (business_id = current_business_id());

-- Item-scoped tables: the item must belong to the current business.
create policy owner_reads_own_demand on demand_estimates for select to prepwise_owner_view
    using (item_id in (select id from items where business_id = current_business_id()));
create policy owner_reads_own_forecasts on forecasts for select to prepwise_owner_view
    using (item_id in (select id from items where business_id = current_business_id()));
create policy owner_reads_own_overrides on overrides for select to prepwise_owner_view
    using (item_id in (select id from items where business_id = current_business_id()));
create policy owner_adds_own_overrides on overrides for insert to prepwise_owner_view
    with check (item_id in (select id from items where business_id = current_business_id()));
-- Blinding (FR-10): on control days the recommendation exists but the owner can't see it.
create policy owner_reads_own_treatment_recs on recommendations for select to prepwise_owner_view
    using (
        arm = 'treatment'
        and item_id in (select id from items where business_id = current_business_id())
    );

-- Public holidays are not private.
create policy anyone_reads_calendar on calendar for select to prepwise_owner_view using (true);
