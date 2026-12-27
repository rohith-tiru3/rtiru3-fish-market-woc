# Gold business reports

The [four saved views](../src/transformation/gold_reports.sql) refresh with the gold stars. Run these commands from the repository root.

```sh
.venv/bin/python -m src.transformation.gold
duckdb lake/gold/market.duckdb
```

```sql
SELECT * FROM gold.weekly_sales ORDER BY week_start, fish_id, store_id, channel;
SELECT * FROM gold.carp_price_cut ORDER BY first_day;
SELECT * FROM gold.top_20_customers ORDER BY spend_rank;
SELECT * FROM gold.order_addresses ORDER BY order_date, order_id;
```

## Weekly sales

The 105 Monday-starting weeks include 41,980 signed units and £725,115.99 after discounts and refunds. The week beginning 16 December 2024 led with £14,037.50. The last week is partial. Each row covers one fish, store and channel with sales activity. Grouping by fish ID keeps different prices for the same fish together.

## Carp price cut

| Period | Days | Net units | Net revenue | Units/day | Revenue/day |
|---|---:|---:|---:|---:|---:|
| £35 through 5 July 2024 | 187 | 109 | £3,696.00 | 0.583 | £19.76 |
| £15 from 6 July 2024 | 544 | 2,202 | £31,753.50 | 4.048 | £58.37 |

Both volume and revenue rose. Daily averages include zero-sale days to account for the unequal periods. Revenue uses actual charges. The comparison alone cannot isolate the effect of the price change from seasonality or other changes.

## Address on each order

Gold uses the customer version already assigned to each order date. Of 9,630 orders, 8,591 have a known postcode district and 1,039 have no known address. A missing walk-in address carries forward the last observed address. Future observations never fill earlier orders. Delivery details are evidence of an address, not proof of residence.

For authorised access to street details, open the matching silver snapshot with `duckdb lake/silver/sales/sales.duckdb` from the repository root. Run the following in that session. The [temporary view](../scripts/restricted_order_addresses.sql) matches the source line IDs and the date the address version began. It leaves street details out of the saved gold database.

```sql
ATTACH 'lake/gold/market.duckdb' AS mart (READ_ONLY);
.read scripts/restricted_order_addresses.sql
SELECT * FROM order_address_details ORDER BY order_date, order_id;
```

## Top 20 customers by net expenditure

The ranking combines address versions by customer ID and subtracts refunds. It excludes unidentified lines. The top 20 spent £94,140.59 across the available 2024–2025 history. ID prefixes are for display only. The saved query returns full IDs and breaks ties by ID.

| Rank | Customer ID prefix | Orders | Net expenditure |
|---:|---|---:|---:|
| 1 | `dbda26d8` | 76 | £6,334.65 |
| 2 | `3191087b` | 50 | £6,112.86 |
| 3 | `9c037309` | 56 | £6,107.73 |
| 4 | `8bf70bdc` | 73 | £5,297.70 |
| 5 | `761bd28e` | 61 | £4,977.67 |
| 6 | `69374503` | 36 | £4,962.95 |
| 7 | `35b6823e` | 58 | £4,901.11 |
| 8 | `59cc1944` | 60 | £4,740.26 |
| 9 | `7e79a4de` | 50 | £4,658.23 |
| 10 | `80e7b074` | 58 | £4,603.67 |
| 11 | `c68584bc` | 55 | £4,592.69 |
| 12 | `aa2f1c77` | 63 | £4,441.38 |
| 13 | `f8db2adb` | 52 | £4,332.60 |
| 14 | `3a4b0284` | 51 | £4,326.16 |
| 15 | `5610a9d1` | 49 | £4,126.40 |
| 16 | `fa8c217f` | 53 | £4,023.72 |
| 17 | `2fae7e0c` | 44 | £3,992.11 |
| 18 | `f32f6d1e` | 52 | £3,983.75 |
| 19 | `e90a6308` | 45 | £3,881.53 |
| 20 | `fc59472e` | 59 | £3,743.42 |
