-- 0007 · SYNTHETIC businesses for the simulated switchback (D1, Stage 8).
-- A synthetic business is replayed by `prepwise synthetic-replay` with a simulated owner.
-- The real nightly run never touches it, its rows are logged with source 'synthetic',
-- and it never gets a weekly report. A business can't be both demo and synthetic.

alter table businesses add column is_synthetic boolean not null default false;
alter table businesses add constraint businesses_demo_or_synthetic
    check (not (is_demo and is_synthetic));
