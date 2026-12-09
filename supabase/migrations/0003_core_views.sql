-- 0003 · Core view: one row per logged item-day with ₹ waste and ₹ lost sales.
-- This is the single SQL home of the ₹ rule for logged data (docs/metrics.md).
-- prepwise.costs.money_lost is the same rule for backtests and simulations; a test keeps them equal.
-- security_invoker: the view obeys the caller's RLS, so the owner view sees only its business.

create view core_item_day with (security_invoker = true) as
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
left join recommendations as r on r.item_id = d.item_id and r.target_date = d.log_date
where d.source <> 'demo';

grant select on core_item_day to prepwise_owner_view;
