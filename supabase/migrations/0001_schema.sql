-- 0001 · Core schema (project brief §6 + D2).
-- Names are unqualified on purpose: objects land in the first schema on search_path
-- (`public` on Supabase; a throwaway schema in tests).
-- Money is ₹ per unit. Quantities are whole units.

create type business_status as enum ('prospect', 'onboarding', 'baseline', 'pilot', 'ended');
create type log_source as enum ('sheet', 'csv', 'demo', 'synthetic');
create type experiment_arm as enum ('control', 'treatment');
create type run_status as enum ('running', 'success', 'partial', 'failed');
create type override_reason as enum ('order', 'weather', 'festival', 'other');

create table businesses (
    id                    uuid primary key default gen_random_uuid(),
    code                  text not null unique check (code ~ '^[A-Za-z0-9-]{2,40}$'),
    type                  text not null
                          check (type in ('bakery', 'cafe', 'sweet_shop', 'cloud_kitchen')),
    city                  text not null,
    timezone              text not null default 'Asia/Kolkata',
    open_time             time not null,
    close_time            time not null,
    owner_link_token_hash text unique check (owner_link_token_hash ~ '^[0-9a-f]{64}$'),
    sheet_id              text unique,
    status                business_status not null default 'prospect',
    is_demo               boolean not null default false,
    consent_at            timestamptz,
    created_at            timestamptz not null default now(),
    check (open_time < close_time)
);
comment on table businesses is
    'One row per outlet. No personal data: owners are identified by code (e.g. P1-bakery-pune).';
comment on column businesses.owner_link_token_hash is
    'sha256 hex of the secret owner-link token. The token itself is never stored.';

create table items (
    id              uuid primary key default gen_random_uuid(),
    business_id     uuid not null references businesses (id) on delete cascade,
    name            text not null check (length(name) between 1 and 60),
    unit_price      numeric(10, 2) not null,
    unit_cost       numeric(10, 2) not null,
    salvage_value   numeric(10, 2) not null default 0,
    batch_size      integer not null default 1 check (batch_size >= 1),
    shelf_life_days integer not null default 1 check (shelf_life_days >= 1),
    min_display_qty integer not null default 0 check (min_display_qty >= 0),
    active          boolean not null default true,
    created_at      timestamptz not null default now(),
    -- Same rule as prepwise.costs.ItemEconomics: 0 <= salvage <= cost < price.
    check (salvage_value >= 0 and salvage_value <= unit_cost and unit_cost < unit_price),
    unique (business_id, name),
    unique (id, business_id)
);

create table business_days (
    business_id uuid not null references businesses (id) on delete cascade,
    day         date not null,
    is_open     boolean not null default true,
    primary key (business_id, day)
);
comment on table business_days is 'D2: open/closed days; denominator for logging compliance.';

create table daily_logs (
    id           uuid primary key default gen_random_uuid(),
    business_id  uuid not null,
    item_id      uuid not null,
    log_date     date not null,
    made_qty     integer not null check (made_qty >= 0),
    leftover_qty integer not null check (leftover_qty >= 0),
    sold_qty     integer generated always as (made_qty - leftover_qty) stored,
    sold_out_at  time,
    source       log_source not null,
    is_synthetic boolean not null,
    ingested_at  timestamptz not null default now(),
    unique (item_id, log_date),
    check (leftover_qty <= made_qty),
    -- A sold-out item has nothing left over.
    check (sold_out_at is null or leftover_qty = 0),
    -- The synthetic flag and the source must agree.
    check (is_synthetic = (source = 'synthetic')),
    foreign key (item_id, business_id) references items (id, business_id) on delete cascade
);

create table demand_estimates (
    item_id    uuid not null references items (id) on delete cascade,
    log_date   date not null,
    demand_est numeric(10, 2) not null check (demand_est >= 0),
    method     text not null,
    run_id     uuid,
    primary key (item_id, log_date)
);
comment on table demand_estimates is
    'D2: censored-demand estimate from prepwise.demand, stored once per item-day.';

create table calendar (
    date          date primary key,
    weekday       smallint generated always as (extract(isodow from date)::smallint) stored,
    is_holiday    boolean not null default false,
    holiday_name  text,
    festival_flag boolean not null default false,
    check (is_holiday or holiday_name is null)
);

create table pipeline_runs (
    id            uuid primary key default gen_random_uuid(),
    started_at    timestamptz not null default now(),
    finished_at   timestamptz,
    status        run_status not null default 'running',
    rows_ingested integer not null default 0,
    rows_rejected integer not null default 0,
    warnings      jsonb not null default '[]'::jsonb,
    duration_ms   integer,
    check (finished_at is null or finished_at >= started_at)
);
-- Run lock (FR-20): at most one run can be 'running' at a time.
create unique index pipeline_runs_one_running on pipeline_runs ((true)) where status = 'running';

create table forecasts (
    id          uuid primary key default gen_random_uuid(),
    item_id     uuid not null references items (id) on delete cascade,
    target_date date not null,
    model       text not null,
    point       numeric(10, 2) not null,
    p10         numeric(10, 2),
    p50         numeric(10, 2),
    p90         numeric(10, 2),
    created_at  timestamptz not null default now(),
    run_id      uuid references pipeline_runs (id) on delete set null,
    unique (item_id, target_date, model),
    check (p10 is null or p50 is null or p90 is null or (p10 <= p50 and p50 <= p90))
);

create table recommendations (
    id              uuid primary key default gen_random_uuid(),
    item_id         uuid not null references items (id) on delete cascade,
    target_date     date not null,
    arm             experiment_arm not null,
    recommended_qty integer not null check (recommended_qty >= 0),
    critical_ratio  numeric(4, 3) not null check (critical_ratio > 0 and critical_ratio < 1),
    reason_text     text not null check (length(reason_text) <= 60),
    run_id          uuid references pipeline_runs (id) on delete set null,
    unique (item_id, target_date)  -- D2: the latest run wins, so re-runs are idempotent
);

create table experiment_assignments (
    business_id uuid not null references businesses (id) on delete cascade,
    date        date not null,
    arm         experiment_arm not null,
    block_id    integer not null,
    created_at  timestamptz not null default now(),
    primary key (business_id, date)
);

create table overrides (
    id             uuid primary key default gen_random_uuid(),
    item_id        uuid not null references items (id) on delete cascade,
    target_date    date not null,
    actual_prep_qty integer not null check (actual_prep_qty >= 0),
    reason         override_reason not null,
    note           text check (length(note) <= 200),
    created_at     timestamptz not null default now()
);

create table events (
    id          uuid primary key default gen_random_uuid(),
    business_id uuid not null references businesses (id) on delete cascade,
    name        text not null check (name in (
                    'owner_view_opened', 'prep_list_printed', 'log_submitted',
                    'override_entered', 'report_opened', 'feedback_submitted')),
    props       jsonb not null default '{}'::jsonb check (jsonb_typeof(props) = 'object'),
    occurred_at timestamptz not null default now()
);

create table feedback (
    id          uuid primary key default gen_random_uuid(),
    business_id uuid not null references businesses (id) on delete cascade,
    rating      smallint not null check (rating between 1 and 5),
    text        text check (length(text) <= 500),
    created_at  timestamptz not null default now()
);

create table checkins (
    id          uuid primary key default gen_random_uuid(),
    business_id uuid not null references businesses (id) on delete cascade,
    date        date not null,
    notes       text not null,
    created_at  timestamptz not null default now()
);

create index daily_logs_business_date on daily_logs (business_id, log_date);
create index forecasts_item_date on forecasts (item_id, target_date);
create index events_business_time on events (business_id, occurred_at);
create index recommendations_target_date on recommendations (target_date);
create index overrides_item_date on overrides (item_id, target_date);

-- Experiment calendar is immutable once a day has started in the business's timezone.
create function experiment_assignment_guard() returns trigger
language plpgsql
set search_path from current
as $$
declare
    tz    text;
    today date;
begin
    select timezone into tz from businesses where id = old.business_id;
    today := (now() at time zone coalesce(tz, 'Asia/Kolkata'))::date;
    if old.date <= today then
        raise exception 'experiment arm for % is locked: the day has started', old.date
            using errcode = 'check_violation';
    end if;
    return case when tg_op = 'DELETE' then old else new end;
end;
$$;

create trigger experiment_assignments_immutable
    before update or delete on experiment_assignments
    for each row execute function experiment_assignment_guard();
