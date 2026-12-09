# Demo data: DEMO DATA (public dataset)

`bread_basket_daily.csv` drives the public demo business `DEMO-bakery` (FR-17). It is **not** data from an Indian business or from the pilot.

- **Source:** "Bakery" by Akashdeep Kuila on Kaggle, transactions of the Bread Basket bakery in Edinburgh ([S39](../../research/sources.csv)). Licence: **CC0 Public Domain**, so it can be aggregated and committed here.
- **How it was made:** `prepwise demo-prepare --raw bakery_sales_revised.csv` (the raw zip stays outside git, in `data/raw/s39/`). The script keeps 7 daily-baked items (Bread, Farm House, Pastry, Medialuna, Cake, Cookies, Sandwich) and drops drinks and occasional items. It writes one row per item per trading day, for the first 161 days (23 whole weeks) from Sun 30 Oct 2016.
- **Columns:** `day` = days since 2016-10-30; `item` = the dataset's item name; `demand` = units sold that day; `sale_minutes` = the minute of day of each unit sold (used for sell-out times). A day with no row was closed.
- **What is simulated** (in `src/prepwise/demo.py`): the calendar (the 161 days loop, weekdays aligned, so there is always a "yesterday"), the owner (gut feel = same weekday last week + 15%, or Prepwise's number on treatment days), and ₹ prices and costs (illustrative, cost ≈ 35% of price). Units sold in the dataset are treated as demand, so a simulated sell-out happens at the time of the Made-th sale.
- Demo rows have `source = 'demo'` and never enter a metric (`core_item_day` filters them out).
