# Fish market data profile

The six files contain **21,837 records**. The tables cover 51 top-level columns and four nested photo fields. Counts describe the raw files before cleaning or deduplication.

**Sales reconciliation.** Recorded totals sum to £757,581.05. Removing exact copies and recalculating lines at the prices charged gives £725,178.33. The **£32,402.72 difference** comprises £3,946.34 from duplicate copies and £28,456.38 from arithmetic errors. This comparison keeps refunds and out-of-period dates and makes no adjustment for list price differences.

| File | Rows | Unique full rows | Extra copies |
|---|---:|---:|---:|
| [data/raw/customer_reviews.jsonl](../data/raw/customer_reviews.jsonl) | 1,800 | 1,800 | 0 |
| [data/raw/fish_market_sales.csv](../data/raw/fish_market_sales.csv) | 17,005 | 16,904 | 101 |
| [data/reference/fish_catalogue.json](../data/reference/fish_catalogue.json) | 10 | 10 | 0 |
| [data/reference/price_list.json](../data/reference/price_list.json) | 19 | 19 | 0 |
| [data/reference/stores.csv](../data/reference/stores.csv) | 3 | 3 | 0 |
| [data/stream/order_events.jsonl](../data/stream/order_events.jsonl) | 3,000 | 3,000 | 0 |

Distinct counts exclude nulls. CSV headers are excluded and fields retain their original case, whitespace and formatting. Empty CSV fields and JSON nulls count as null. A missing photo counts as null for each nested field. Each complete photo object and each ordered tag array count as one value in their respective columns.

## customer_reviews

| Column | Row count | Distinct non-null | Null count | Null % |
|---|---:|---:|---:|---:|
| `review_id` | 1,800 | 1,800 | 0 | 0.00% |
| `posted_at` | 1,800 | 1,798 | 0 | 0.00% |
| `customer_name` | 1,800 | 619 | 0 | 0.00% |
| `customer_ref` | 1,800 | 674 | 0 | 0.00% |
| `fish` | 1,800 | 10 | 146 | 8.11% |
| `rating` | 1,800 | 5 | 0 | 0.00% |
| `title` | 1,800 | 11 | 0 | 0.00% |
| `text` | 1,800 | 162 | 0 | 0.00% |
| `likes` | 1,800 | 54 | 0 | 0.00% |
| `photo` | 1,800 | 570 | 1,230 | 68.33% |
| `photo.file` | 1,800 | 570 | 1,230 | 68.33% |
| `photo.tags` | 1,800 | 426 | 1,230 | 68.33% |
| `photo.width` | 1,800 | 1 | 1,230 | 68.33% |
| `photo.height` | 1,800 | 1 | 1,230 | 68.33% |

## fish_market_sales

| Column | Row count | Distinct non-null | Null count | Null % |
|---|---:|---:|---:|---:|
| `Order ID` | 17,005 | 9,631 | 0 | 0.00% |
| `Order Date` | 17,005 | 9,182 | 0 | 0.00% |
| `Customer Name` | 17,005 | 1,103 | 0 | 0.00% |
| `Email` | 17,005 | 899 | 507 | 2.98% |
| `Phone` | 17,005 | 1,350 | 343 | 2.02% |
| `Delivery Address` | 17,005 | 772 | 9,358 | 55.03% |
| `Postcode` | 17,005 | 1,446 | 9,358 | 55.03% |
| `Fish` | 17,005 | 47 | 0 | 0.00% |
| `Quantity` | 17,005 | 28 | 0 | 0.00% |
| `Unit Price` | 17,005 | 36 | 0 | 0.00% |
| `Discount` | 17,005 | 1 | 15,892 | 93.45% |
| `Line Total` | 17,005 | 292 | 0 | 0.00% |
| `Sales Channel` | 17,005 | 11 | 0 | 0.00% |
| `Store` | 17,005 | 3 | 0 | 0.00% |
| `Payment Method` | 17,005 | 3 | 0 | 0.00% |
| `Notes` | 17,005 | 6 | 14,016 | 82.42% |

## fish_catalogue

| Column | Row count | Distinct non-null | Null count | Null % |
|---|---:|---:|---:|---:|
| `fish_id` | 10 | 10 | 0 | 0.00% |
| `name` | 10 | 10 | 0 | 0.00% |
| `category` | 10 | 3 | 0 | 0.00% |
| `origin` | 10 | 8 | 0 | 0.00% |
| `unit` | 10 | 3 | 0 | 0.00% |
| `msc_certified` | 10 | 2 | 0 | 0.00% |

## price_list

| Column | Row count | Distinct non-null | Null count | Null % |
|---|---:|---:|---:|---:|
| `fish_id` | 19 | 10 | 0 | 0.00% |
| `fish` | 19 | 10 | 0 | 0.00% |
| `price_gbp` | 19 | 18 | 0 | 0.00% |
| `valid_from` | 19 | 4 | 0 | 0.00% |
| `valid_to` | 19 | 3 | 10 | 52.63% |

## stores

| Column | Row count | Distinct non-null | Null count | Null % |
|---|---:|---:|---:|---:|
| `store_id` | 3 | 3 | 0 | 0.00% |
| `store_name` | 3 | 3 | 0 | 0.00% |
| `area` | 3 | 3 | 0 | 0.00% |
| `postcode_district` | 3 | 3 | 0 | 0.00% |
| `opened_on` | 3 | 3 | 0 | 0.00% |

## order_events

| Column | Row count | Distinct non-null | Null count | Null % |
|---|---:|---:|---:|---:|
| `event_id` | 3,000 | 3,000 | 0 | 0.00% |
| `event_time` | 3,000 | 2,878 | 0 | 0.00% |
| `event_type` | 3,000 | 1 | 0 | 0.00% |
| `order_id` | 3,000 | 1,308 | 0 | 0.00% |
| `channel` | 3,000 | 3 | 0 | 0.00% |
| `store_id` | 3,000 | 3 | 0 | 0.00% |
| `fish_id` | 3,000 | 10 | 0 | 0.00% |
| `quantity` | 3,000 | 3 | 0 | 0.00% |
| `unit_price_gbp` | 3,000 | 9 | 0 | 0.00% |

## Data quality findings

Counts below refer to source rows unless stated otherwise. A row can have more than one issue.

### Sales amounts and order integrity

| Finding | Evidence and treatment |
|---|---|
| Exact duplicates | 101 extra copies across 17,005 lines. Keep one copy per identical row and preserve source positions for audit. The 9,631 order IDs repeat legitimately across lines. |
| Incorrect line totals | After deduplication, 72 totals are exactly ten times the expected amount. Recalculate quantity × charged unit price × (1 − discount rate), rounded half up to pennies. Retain the reported amount for comparison. |
| Previous list prices | Of 17,002 lines dated 2024–2025, 106 use a previous price. Three carp lines show £35 instead of £15. The other 103 are below list. Verify the charges before making corrections. |
| Mixed numeric formats | 2,601 unit prices start with £. Strip the symbol before decimal conversion. The 1,113 populated discounts are all `10%`. Treat blanks as zero for reconciliation. |
| Refunds | All 64 negative quantities carry the note `Refund`. Preserve their sign. There are no zero quantities or nonpositive unit prices. The spreadsheet provides no original sale reference for a refund. |
| Line identity | The spreadsheet lacks a line ID. Across 412 orders, lines have multiple distinct non-null notes. Preserve notes on individual lines. Payment method is consistent within each order. |

### Sales dates and labels

- **Three date formats.** 12,365 values have a date and time, 3,822 use day/month/year and 818 use day, abbreviated month and year. The 4,640 date-only values lack time precision. A month-first parser would silently change 1,328 valid day-first dates.
- **Year outliers.** Orders `FM-007119`, `FM-008769` and `FM-009545` each contain a line dated 2052, outside the 2024–2025 reporting period. Two orders contain conflicting calendar dates. Verify the three lines before assigning a year.
- **Fish names.** 47 raw labels represent 10 products. Of 1,009 noncanonical labels, 278 have surrounding spaces. After trimming and ignoring case, 174 still need aliases. Map Samon → Salmon (45), Makerel → Mackerel (32), Seabass → Sea Bass (32), Tuna fish → Tuna (26), Sardine → Sardines (20) and Hadock → Haddock (19).
- **Channels.** 1,339 sales rows use alternative labels. Group `walk in`, `WALK-IN` and `Store` under Walk-in, `Website`, `web` and `online` under Online, and `Telephone` and `phone order` under Phone. Map the stream's `walk_in`, `online` and `phone` to the same three groups.

### Customer identity and delivery

- 507 lines lack email, 343 lack phone and 13 lack both. Of populated phones, 818 omit the usual space. Keep phone numbers as text to preserve leading zeroes.
- 124 customer names have surrounding whitespace and 206 are entirely upper or lower case. After trimming and ignoring case, 80 names map to more than one email. A name alone cannot identify a customer.
- 805 postcodes use lowercase letters or omit the space. Among email addresses, 46 link to two distinct delivery addresses and one links to seven. Retain the destination recorded on each order and investigate frequent changes.
- All 9,358 missing delivery addresses and postcodes belong to walk-ins. Other channels have both fields populated. These blanks and optional notes are expected. Restrict access to names and contact details.

### Reviews and photos

- 146 reviews have no fish, including 56 with photos. Keep them in overall ratings and report them separately in product analysis. All populated fish names match the catalogue.
- Two reviews share one customer reference absent from the SHA-256 hashes of trimmed, lowercased sales emails. Leave that reference unresolved. There are 53 names shared by multiple review references. Reviews lack an order ID, so matching a customer cannot establish a particular purchase.
- Only 162 distinct texts appear across 1,800 unique review IDs. There are 56 all-uppercase reviews. Text and timestamps can repeat, so use the review ID for deduplication. Ratings range from 1 to 5 and likes from 0 to 334.
- The 1,230 missing photos are optional. All 570 populated photo objects contain complete metadata. No image files accompany the metadata under `data/`, so the referenced images cannot be verified locally.

### Catalogue, prices and stores

- All 10 fish IDs and names are unique. The 19 price records match the catalogue by both ID and name. A price alone cannot identify a product. Tuna and Marlin share a £100 price.
- All 19 fish ID and start date pairs are unique. Inclusive validity periods have no gaps or overlaps. Each fish has one open-ended period, explaining the 10 null end dates. Use the sale date when looking up a price.
- The three store IDs and names are unique. No store fields are missing. Every sales store name and event store ID resolves to a store.

### Order events

- All 3,000 unique events are `order_line_created` on 20 December 2025 between 08:00:16 and 17:59:09. This single-day sample contains no payment, completion or customer evidence. None of its 1,308 order IDs matches the sales extract. Counting events as completed sales could distort revenue.
- Only 2,676 distinct order and fish pairs occur. Deduplicating on that pair would lose 324 events. Use `event_id`. Store and channel remain consistent within each order.
- 892 orders have more than one event time. For 265 orders, the first and last events are over six hours apart. Check whether these represent long-running orders or reused IDs before estimating order duration. Event and review timestamps lack timezone offsets and can repeat.
- Quantities range from 1 to 3. All event fish IDs resolve and all event unit prices match the effective price list.

## Reproduce the checks

Run these commands from the repository root. The [six-file profile](../scripts/profile_all.sql) produces the tables. The [quality checks](../scripts/profile.sql) cover reconciliation, dates, labels and cross-file matching.

```sh
duckdb -bail -markdown :memory: < scripts/profile_all.sql
duckdb -bail -markdown :memory: < scripts/profile.sql
```

To check the six-hour observation independently, run this query in DuckDB.

```sql
SELECT count(*) AS orders_over_six_hours
FROM (
    SELECT order_id
    FROM 'data/stream/order_events.jsonl'
    GROUP BY order_id
    HAVING max(event_time) - min(event_time) > INTERVAL '6 hours'
);
```
