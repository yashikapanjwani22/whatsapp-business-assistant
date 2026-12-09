# Metrics: definitions and exact SQL

All SQL is PostgreSQL against the data model (project brief §6 plus the two tables added in [D2](decision-log.md#d2--2026-12-09--data-model-additions-for-metrics): `demand_estimates`, `business_days`). The Stage 5 migrations implement these views exactly. Demo rows (`source = 'demo'`) never enter a metric. **SYNTHETIC rows are analysed separately and always labelled**; real-pilot dashboards filter `is_synthetic = false`.

## Metric tree
```mermaid
flowchart TD
    NS["North Star: ₹ lost per item-day vs own baseline"]
    NS --> W["Waste ₹ per item-day"]
    NS --> L["Lost-sales ₹ per item-day"]
    W --> Q["Quantity quality: newsvendor quantile, rounding"]
    L --> Q
    Q --> F["Forecast quality: WAPE, bias"]
    Q --> FR["Follow rate (treatment days)"]
    F --> C["Logging compliance (data the model learns from)"]
    FR --> T["Trust: reasons, overrides, rating"]
    C --> E["Owner effort ≤ 2 min/day"]
    T --> O["Owner view opens / week"]
    G1["Guardrail: sell-out rate must not rise"] -.-> NS
    G2["Guardrail: pipeline success ≥ 99%"] -.-> C
    G3["Guardrail: no item cut to 0 without OK"] -.-> Q
```

## Core view: one row per logged item-day
The single SQL home of the ₹ rules for logged data. `prepwise.costs.money_lost` is the same rule for simulations and backtests; a Stage 6 test checks that both give identical numbers on a fixture.
```sql
CREATE VIEW core_item_day AS
WITH first_experiment_day AS (
    SELECT business_id, min(date) AS first_day
    FROM experiment_assignments
    GROUP BY business_id
)
SELECT
    d.business_id,
    d.item_id,
    d.log_date,
    d.made_qty,
    d.leftover_qty,
    d.sold_qty,                                            -- generated: made − leftover
    d.sold_out_at,
    (d.sold_out_at IS NOT NULL)                            AS sold_out,
    coalesce(de.demand_est, d.sold_qty)                    AS demand_est,
    i.unit_price,
    i.unit_cost,
    i.salvage_value,
    d.leftover_qty * (i.unit_cost - i.salvage_value)       AS waste_money,
    greatest(coalesce(de.demand_est, d.sold_qty) - d.sold_qty, 0)
        * (i.unit_price - i.unit_cost)                     AS lost_sales_money,
    CASE WHEN fe.first_day IS NULL OR d.log_date < fe.first_day
         THEN 'baseline' ELSE 'experiment' END             AS phase,
    ea.arm,                                                -- NULL in baseline
    r.recommended_qty,
    d.is_synthetic,
    d.source
FROM daily_logs AS d
JOIN items AS i ON i.id = d.item_id
LEFT JOIN demand_estimates AS de ON de.item_id = d.item_id AND de.log_date = d.log_date
LEFT JOIN first_experiment_day AS fe ON fe.business_id = d.business_id
LEFT JOIN experiment_assignments AS ea ON ea.business_id = d.business_id AND ea.date = d.log_date
LEFT JOIN recommendations AS r ON r.item_id = d.item_id AND r.target_date = d.log_date
WHERE d.source <> 'demo';
```
*Waste uses logged leftovers: when nothing sold out, leftover = made − demand. Lost sales use the censored-demand estimate: only non-zero on sell-out days. v1 uses the item's current price; price history is Later.*

---

## North Star: ₹ lost per item-day, vs own baseline
**Definition:** mean of (waste ₹ + lost-sales ₹) over item-days, per business, compared between the baseline phase and each experiment arm. **Lower is better.**
```sql
WITH by_group AS (
    SELECT business_id,
           coalesce(arm::text, phase) AS grp,        -- 'baseline' | 'control' | 'treatment'
           avg(waste_money + lost_sales_money) AS money_lost_per_item_day,
           count(*) AS item_days
    FROM core_item_day
    WHERE is_synthetic = false                        -- set true for the SYNTHETIC analysis
    GROUP BY business_id, coalesce(arm::text, phase)
)
SELECT g.business_id, g.grp, g.item_days,
       round(g.money_lost_per_item_day, 2) AS money_lost_per_item_day,
       round(100 * (g.money_lost_per_item_day / b.money_lost_per_item_day - 1), 1)
           AS pct_vs_baseline
FROM by_group AS g
JOIN by_group AS b ON b.business_id = g.business_id AND b.grp = 'baseline'
ORDER BY g.business_id, g.grp;
```
Confidence intervals come from the Python analysis (bootstrap over days, business-clustered regression), not from SQL.

## Input metrics
### Logging compliance
**Definition:** share of open days on which *every* active item has made and left-over values. Target ≥ 80% (H2 threshold 60%).
```sql
WITH open_days AS (
    SELECT business_id, day FROM business_days
    WHERE is_open AND day < current_date
),
active_items AS (
    SELECT business_id, count(*) AS n FROM items WHERE active GROUP BY business_id
),
logged AS (
    SELECT d.business_id, d.log_date, count(*) AS n
    FROM daily_logs AS d
    JOIN items AS i ON i.id = d.item_id AND i.active
    WHERE d.made_qty IS NOT NULL AND d.leftover_qty IS NOT NULL
    GROUP BY d.business_id, d.log_date
)
SELECT o.business_id,
       count(*) AS open_days,
       count(*) FILTER (WHERE l.n >= a.n) AS complete_days,
       round(100.0 * count(*) FILTER (WHERE l.n >= a.n) / count(*), 1) AS compliance_pct
FROM open_days AS o
JOIN active_items AS a ON a.business_id = o.business_id
LEFT JOIN logged AS l ON l.business_id = o.business_id AND l.log_date = o.day
GROUP BY o.business_id;
```

### Follow rate
**Definition:** share of treatment item-days where the quantity made is within ±10% of the recommendation (H4).
```sql
SELECT business_id,
       count(*) AS treatment_item_days,
       round(100.0 * count(*) FILTER (
           WHERE abs(made_qty - recommended_qty) <= 0.10 * recommended_qty
       ) / count(*), 1) AS follow_rate_pct
FROM core_item_day
WHERE arm = 'treatment' AND recommended_qty > 0
GROUP BY business_id;
```

### Owner view opens per week
```sql
SELECT business_id,
       date_trunc('week', occurred_at AT TIME ZONE 'Asia/Kolkata') AS week,
       count(*) AS opens
FROM events
WHERE name = 'owner_view_opened'
GROUP BY business_id, week
ORDER BY business_id, week;
```

### Owner effort (time to log)
Self-reported minutes from the weekly check-in, stored as `checkins.notes` with a `minutes_to_log: N` line. Target ≤ 2. **Untestable without real owners** ([D1](decision-log.md)).

## Model metrics
### WAPE and bias (p50 forecast vs estimated demand)
```sql
SELECT r.business_id, f.model,
       round(100 * sum(abs(f.p50 - c.demand_est)) / nullif(sum(c.demand_est), 0), 1) AS wape_pct,
       round(100 * sum(f.p50 - c.demand_est) / nullif(sum(c.demand_est), 0), 1)      AS bias_pct
FROM forecasts AS f
JOIN core_item_day AS c ON c.item_id = f.item_id AND c.log_date = f.target_date
JOIN items AS r ON r.id = f.item_id
GROUP BY r.business_id, f.model;
```
WAPE is diagnostic only. **₹ decides** model choice ([backtest](backtest-results.md)).

## Guardrails
### Sell-out rate must not rise
```sql
SELECT business_id, coalesce(arm::text, phase) AS grp,
       round(100.0 * avg(sold_out::int), 1) AS sell_out_item_day_pct
FROM core_item_day
GROUP BY business_id, grp;
```
### No active item recommended at 0 without the owner's OK (must be 0 rows)
```sql
SELECT r.item_id, r.target_date
FROM recommendations AS r
JOIN items AS i ON i.id = r.item_id
WHERE i.active AND r.recommended_qty = 0;
```
### Pipeline success rate (target ≥ 99%)
```sql
SELECT round(100.0 * avg((status = 'success')::int), 2) AS success_pct,
       count(*) AS runs,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms) AS p95_duration_ms
FROM pipeline_runs
WHERE started_at >= now() - interval '30 days';
```
### Zero cross-business data leaks
Not a SQL metric: enforced by RLS on every table and an automated test that connects as business B and must read 0 rows of business A (NFR-4).

## Qualitative
- **Trust:** feedback rating (1–5) trend per business: `SELECT business_id, date_trunc('week', created_at) wk, avg(rating) FROM feedback GROUP BY 1, 2;`
- **Override themes:** `SELECT reason, count(*) FROM overrides GROUP BY reason ORDER BY 2 DESC;`, with free-text reasons coded into themes in the iteration log.
