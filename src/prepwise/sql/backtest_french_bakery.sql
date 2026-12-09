-- BACKTEST (public data): French bakery daily sales (Kaggle, "Data files © Original Authors").
-- Input: a view `raw_sales` over the original CSV, all columns as text.
-- Output tables: stg_sales → open_days, regular_items, item_prices, core_item_day,
--                item_slot_sales, dq_summary.

-- Staging: typed and cleaned, one row per sale line.
CREATE OR REPLACE TABLE stg_sales AS
SELECT
    CAST("date" AS DATE) AS sale_date,
    CAST(split_part("time", ':', 1) AS INTEGER) * 60
        + CAST(split_part("time", ':', 2) AS INTEGER) AS sale_minute,
    upper(trim(article)) AS item,
    CAST(Quantity AS DOUBLE) AS quantity,
    CAST(replace(regexp_replace(unit_price, '[^0-9,]', '', 'g'), ',', '.') AS DOUBLE)
        AS unit_price_eur
FROM raw_sales
WHERE article IS NOT NULL
  AND trim(article) NOT IN ('', '.');

-- Data quality summary (negative quantities are returns/corrections; they are netted per day).
CREATE OR REPLACE TABLE dq_summary AS
SELECT
    count(*) AS sale_lines,
    count(*) FILTER (WHERE quantity < 0) AS negative_qty_lines,
    count(*) FILTER (WHERE unit_price_eur = 0) AS zero_price_lines,
    count(DISTINCT sale_date) AS open_days,
    count(DISTINCT item) AS items
FROM stg_sales;

CREATE OR REPLACE TABLE open_days AS
SELECT DISTINCT sale_date FROM stg_sales;

-- Items in scope: prepared daily (drinks, coffee and the sandwich meal deal are excluded)
-- and sold on at least 80% of open days.
CREATE OR REPLACE TABLE regular_items AS
WITH n AS (SELECT count(*) AS n_days FROM open_days)
SELECT s.item
FROM stg_sales AS s, n
WHERE s.quantity > 0
  AND s.item NOT IN ('BOISSON 33CL', 'CAFE OU EAU', 'FORMULE SANDWICH')
GROUP BY s.item, n.n_days
HAVING count(DISTINCT s.sale_date) >= 0.8 * n.n_days;

CREATE OR REPLACE TABLE item_prices AS
SELECT item, median(unit_price_eur) AS unit_price_eur
FROM stg_sales
WHERE quantity > 0
  AND unit_price_eur > 0
  AND item IN (SELECT item FROM regular_items)
GROUP BY item;

-- Core: one row per item × calendar day. Closed days have sold_qty NULL.
CREATE OR REPLACE TABLE core_item_day AS
WITH bounds AS (
    SELECT min(sale_date) AS d0, max(sale_date) AS d1 FROM open_days
),
cal AS (
    SELECT CAST(r.range AS DATE) AS day
    FROM bounds, range(bounds.d0, bounds.d1 + INTERVAL 1 DAY, INTERVAL 1 DAY) AS r
),
daily AS (
    SELECT
        item,
        sale_date,
        sum(quantity) AS net_qty,
        max(CASE WHEN quantity > 0 THEN sale_minute END) AS last_sale_minute
    FROM stg_sales
    WHERE item IN (SELECT item FROM regular_items)
    GROUP BY item, sale_date
)
SELECT
    ri.item,
    cal.day AS "date",
    (od.sale_date IS NOT NULL) AS is_open,
    CASE WHEN od.sale_date IS NULL THEN NULL ELSE greatest(coalesce(d.net_qty, 0), 0) END
        AS sold_qty,
    d.last_sale_minute
FROM regular_items AS ri
CROSS JOIN cal
LEFT JOIN open_days AS od ON od.sale_date = cal.day
LEFT JOIN daily AS d ON d.item = ri.item AND d.sale_date = cal.day
ORDER BY ri.item, cal.day;

-- Intraday: units sold per 30-minute slot, per item (for the demand-censoring profile).
CREATE OR REPLACE TABLE item_slot_sales AS
SELECT item, (sale_minute // 30) * 30 AS slot_minute, sum(quantity) AS qty
FROM stg_sales
WHERE quantity > 0
  AND item IN (SELECT item FROM regular_items)
GROUP BY item, slot_minute
ORDER BY item, slot_minute;
