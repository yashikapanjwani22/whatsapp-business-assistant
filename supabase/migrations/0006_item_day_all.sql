-- 0006 · The ₹ rule for every logged item-day, demo included (Stage 7).
-- core_item_day (0003) excludes the demo business, so no metric or report can count it
-- (FR-17, TC-23.2). The owner view must still show the demo business its own ₹ numbers.
-- So the rule moves into item_day_all, and core_item_day becomes item_day_all minus demo:
-- one definition of the ₹ rule, two scopes. Columns, order and types are unchanged.

create view item_day_all with (security_invoker = true) as
with first_experiment_day as (
    select business_id, min(date) as first_day
    from experiment_assignments
    group by business_id
)
select
    d.business_id,
    d.item_id,
    d.log_date,
    d.made_qty,
    d.leftover_qty,
    d.sold_qty,
    d.sold_out_at,
    (d.sold_out_at is not null)                            as sold_out,
    coalesce(de.demand_est, d.sold_qty)                    as demand_est,
    i.unit_price,
    i.unit_cost,
    i.salvage_value,
    d.leftover_qty * (i.unit_cost - i.salvage_value)       as waste_money,
    greatest(coalesce(de.demand_est, d.sold_qty) - d.sold_qty, 0)
        * (i.unit_price - i.unit_cost)                     as lost_sales_money,
    case when fe.first_day is null or d.log_date < fe.first_day
         then 'baseline' else 'experiment' end             as phase,
    ea.arm,
    r.recommended_qty,
    d.is_synthetic,
    d.source
from daily_logs as d
join items as i on i.id = d.item_id
left join demand_estimates as de on de.item_id = d.item_id and de.log_date = d.log_date
left join first_experiment_day as fe on fe.business_id = d.business_id
left join experiment_assignments as ea on ea.business_id = d.business_id and ea.date = d.log_date
left join recommendations as r on r.item_id = d.item_id and r.target_date = d.log_date;

create or replace view core_item_day with (security_invoker = true) as
select * from item_day_all where source <> 'demo';

grant select on item_day_all to prepwise_owner_view;
do $$
declare
    r text;
begin
    foreach r in array array['anon', 'authenticated'] loop
        if exists (select 1 from pg_roles where rolname = r) then
            execute format('revoke all on item_day_all from %I', r);
        end if;
    end loop;
end;
$$;
