-- 0005 · Nightly pipeline bookkeeping (FR-20, US-14, US-17, NFR-7).
-- pipeline_runs (0001) records one row per run. This adds what each run did per business,
-- so one business failing is recorded without hiding the others (TC-14.3), the 05:00
-- catch-up run can skip businesses already done, and usage is counted per run.

alter table pipeline_runs
    add column target_date date,
    add column stats jsonb not null default '{}'::jsonb check (jsonb_typeof(stats) = 'object');
comment on column pipeline_runs.stats is
    'NFR-7 usage counters: Sheets reads/writes, emails sent, businesses processed.';

create table run_businesses (
    run_id        uuid not null references pipeline_runs (id) on delete cascade,
    business_id   uuid not null references businesses (id) on delete cascade,
    target_date   date not null,
    status        run_status not null check (status in ('success', 'failed')),
    step          text not null,  -- last step reached; on failure, the step that failed
    arm           experiment_arm,
    rows_ingested integer not null default 0 check (rows_ingested >= 0),
    rows_rejected integer not null default 0 check (rows_rejected >= 0),
    warnings      jsonb not null default '[]'::jsonb check (jsonb_typeof(warnings) = 'array'),
    finished_at   timestamptz not null default now(),
    primary key (run_id, business_id)
);
comment on table run_businesses is
    'One row per business per pipeline run: outcome, failing step and data-quality issues. '
    'Issues name a rule, a row and an item, never personal data.';
create index run_businesses_lookup on run_businesses (business_id, target_date, status);

-- Operator-only, like pipeline_runs: RLS on, no policies, no grants to the owner view.
alter table run_businesses enable row level security;
do $$
declare
    r text;
begin
    foreach r in array array['anon', 'authenticated'] loop
        if exists (select 1 from pg_roles where rolname = r) then
            execute format('revoke all on run_businesses from %I', r);
        end if;
    end loop;
end;
$$;
