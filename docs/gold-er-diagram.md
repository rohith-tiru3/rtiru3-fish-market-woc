# Fish market gold star schema

See the [Gold data dictionary](gold-data-dictionary.md) for column definitions, types and null counts.

The sales and review stars share calendar, customer and fish dimensions. Store and channel apply only to sales. A review has no order reference, so comparing sales with ratings requires aggregating each fact separately to a common level such as calendar month and fish ID.

## fact_sales

**Grain.** One row represents one accepted, deduplicated fish line in an order, including a refund line when the quantity is negative.

**Measures and flags**

| Column | Meaning | Aggregation |
|---|---|---|
| `quantity` | Signed number of units sold or returned | Sum within compatible units |
| `unit_price_gbp` | Actual price charged per unit before discount | Never sum. For a sales-only weighted average, divide gross sales by positive units sold. |
| `discount_pct` | Percentage points from 0 to 100, with a blank sales discount treated as zero | Weight by gross sales value when combining sale lines |
| `line_total_gbp` | Signed amount after discount, rounded to pennies per line | Sum for net revenue |
| `is_refund` | True when quantity is negative | Count true rows for refund lines |

**Foreign keys**

| Column | References | Lookup |
|---|---|---|
| `order_date_key` | `dim_date.date_key` | Parsed order date |
| `customer_key` | `dim_customer.customer_key` | Customer version on the order date |
| `fish_key` | `dim_fish.fish_key` | Product and price version on the order date |
| `store_key` | `dim_store.store_key` | Store name resolved to the reference store ID |
| `channel_key` | `dim_channel.channel_key` | Normalised sales channel |

**Keys and loading.** Use a stable `sales_line_id` from silver as the primary key. Preserve `order_id` on each line and count distinct order IDs for order counts. The spreadsheet lacks a line ID. For this extract, preserve the source file version and original row number of the retained copy so reloads are repeatable. The 17,005 source rows yield 16,904 distinct lines before validation. Quarantine conflicting lines rather than silently merging them.

Recalculate `line_total_gbp` as `round(quantity × unit_price_gbp × (1 − discount_pct / 100), 2)` using decimal arithmetic and half-up rounding. Keep reported totals in silver for audit. The [profile](profiling.md) found 72 tenfold errors and 106 historical list-price mismatches. Preserve the charged price when it differs from the list price. Exclude order creation events from revenue because they provide no evidence of payment or completion.

## fact_reviews

**Grain.** One row represents one published customer review identified by `review_id`, whether or not it identifies a fish or includes a photo.

**Measures and flags**

| Column | Meaning | Aggregation |
|---|---|---|
| `rating` | Integer from 1 to 5 | Average over reviews and report the review count |
| `likes` | Latest observed nonnegative like count | Sum once per review at the same reporting cut-off |
| `has_photo` | True when the photo object is populated | Count true rows or divide by all reviews for photo share |
| `sentiment_score` | Optional model-derived score, null until scored | Average scored reviews and report coverage |

**Foreign keys**

| Column | References | Lookup |
|---|---|---|
| `posted_date_key` | `dim_date.date_key` | Calendar date of `posted_at` |
| `customer_key` | `dim_customer.customer_key` | Customer version on the posting date |
| `fish_key` | `dim_fish.fish_key` | Product version on the posting date, or Unspecified |

**Keys and loading.** Upsert by `review_id` so refreshed likes do not duplicate a review. Retain all 1,800 reviews, including the 146 with no fish. Count rows for review volume. Exclude the Unspecified member from product rankings. Keep text and nested photo tags in silver to avoid multiplying review rows.

## Dimensions

| Dimension | One row represents | Business key and history | Attributes and sources |
|---|---|---|---|
| `dim_date` | One calendar day | Integer `date_key` in YYYYMMDD format. Unique `calendar_date`. Static. | Generate every date across the validated sales and review ranges, including days without activity. Include weekday, ISO week and ISO year, month, quarter and calendar year. |
| `dim_customer` | One observed address version of a customer | Stable `customer_id`. Unique pair of customer ID and start date. Type 2 for address changes. | Derive identity from sales contacts and review references. Expose postcode district and validity fields. Keep names, raw email, phone and full address in restricted storage. |
| `dim_fish` | One fish product during one list-price period | Stable `fish_id`. Unique pair of fish ID and start date. Type 2 for list prices. | Join `fish_catalogue.json` and `price_list.json` by fish ID. Keep name, category, origin, unit, MSC certification, GBP list price and validity fields. |
| `dim_store` | One store | Unique `store_id`. Type 1 for corrections. | From `stores.csv` retain store name, area, postcode district and opening date. |
| `dim_channel` | One canonical sales channel | Unique channel name. Type 1 for label corrections. | Map Walk-in, Store and walk in to Walk-in. Map Online, Website and web to Online. Map Phone, Telephone and phone order to Phone. Trim and ignore case first. |

### Identity and history rules

- Match sales by the SHA-256 hash of trimmed, lowercased email, which corresponds to the review `customer_ref`. Use a normalised phone only if it uniquely identifies a known customer. Route ambiguous identities to an Unknown member. Never join on name alone. Create a reference-only customer for the one unmatched reference covering two reviews.
- Detect address changes using the full normalised address and postcode in restricted storage. A missing walk-in address leaves the previous address unchanged. Begin a new version on the first observed date of a changed address. Preserve an unknown-address version for earlier activity. Flag conflicting addresses on the same day for review.
- Allocate a new surrogate key per Type 2 version. Use inclusive dates, with null `valid_to` and `is_current = true` for the open version. Prevent overlapping periods. Resolve each dated fact to one version. Quarantine invalid dates and unmatched supplied fish names. Reserve fish key 0 for reviews where no fish was supplied.
- For example, carp (`F05`) has a £35 version from 1 January through 5 July 2024 and a £15 version beginning 6 July 2024. A review on 5 July and a sale on 6 July use different fish keys. Group by `fish_id` to report carp across both versions.

## Relationships

```mermaid
erDiagram
    dim_date ||..o{ fact_sales : order_date_key
    dim_customer ||..o{ fact_sales : customer_key
    dim_fish ||..o{ fact_sales : fish_key
    dim_store ||..o{ fact_sales : store_key
    dim_channel ||..o{ fact_sales : channel_key
    dim_date ||..o{ fact_reviews : posted_date_key
    dim_customer ||..o{ fact_reviews : customer_key
    dim_fish ||..o{ fact_reviews : fish_key

    fact_sales {
        string sales_line_id PK
        string order_id
        int order_date_key FK
        int customer_key FK
        int fish_key FK
        int store_key FK
        int channel_key FK
        int quantity
        decimal unit_price_gbp
        decimal discount_pct
        decimal line_total_gbp
        boolean is_refund
    }
    fact_reviews {
        string review_id PK
        int posted_date_key FK
        int customer_key FK
        int fish_key FK
        int rating
        int likes
        boolean has_photo
        decimal sentiment_score
    }
    dim_date {
        int date_key PK
        date calendar_date UK
        string day_name
        int iso_week
        int iso_year
        int month
        int quarter
        int year
    }
    dim_customer {
        int customer_key PK
        string customer_id
        string postcode_district
        date valid_from
        date valid_to
        boolean is_current
    }
    dim_fish {
        int fish_key PK
        string fish_id
        string name
        string category
        string origin
        string unit
        boolean msc_certified
        decimal list_price_gbp
        date valid_from
        date valid_to
        boolean is_current
    }
    dim_store {
        int store_key PK
        string store_id UK
        string store_name
        string area
        string postcode_district
        date opened_on
    }
    dim_channel {
        int channel_key PK
        string channel UK
    }
```

## Differences from the suggested model

The [suggested model](target_model.md) assumes one fish type per order. That holds for this cleaned extract. A separate line key also allows repeated purchases of the same fish within an order. The customer dimension limits contact details in general reporting. ISO year prevents mixing weeks across calendar years. Product origin, certification and unit support sourcing and quantity analysis, while store district and opening date support regional and store-age comparisons.

## Build and inspect the local gold database

Run from the repository root after local file and API ingestion.

```sh
.venv/bin/python -m src.transformation.gold
.venv/bin/python -m unittest tests.test_gold
duckdb lake/gold/market.duckdb
```

The [runner](../src/transformation/gold.py) replays the silver sales contract in memory against the committed bronze files. It verifies review page checksums and keeps the latest ingested record per review ID across successful API batches. The [SQL](../src/transformation/gold.sql) publishes both stars together. No raw contact fields or review text are copied into the gold database.

The training snapshot contains 731 dates, 3 stores, 3 channels, 19 fish price periods plus Unspecified, and 1,486 customer rows including Unknown. The 900 identified customers include one seen only in reviews. Key 0 covers four unresolved sales lines and, separately in the fish dimension, 146 reviews without a named product. Address history starts at first activity. Before an address is known, the district remains null. A later walk-in with no address preserves the last known version.

This is a full refresh. Integer version keys are deterministic for unchanged inputs but can be renumbered by backdated records. Use business IDs across refreshes. Same-day conflicting addresses, missing dimension matches and overlapping prices stop publication for investigation. Correct the upstream input and rerun. Silver sales quarantine is applied before this step.

```sql
SELECT fish_id, list_price_gbp, valid_from, valid_to, is_current
FROM gold.dim_fish
WHERE fish_id = 'F05'
ORDER BY valid_from;

SELECT count(*) AS sales_lines, sum(line_total_gbp) AS net_sales_gbp
FROM gold.fact_sales;

SELECT count(*) AS reviews, countif(fish_key = 0) AS unspecified_fish
FROM gold.fact_reviews;
```

The verified build produced 16,901 sales lines, £725,115.99 in signed revenue and 1,800 reviews.

## Gold data quality checks

The [validator](../src/quality/gold.py) runs inside the refresh transaction. A failed check rolls back publication and reports the affected columns and failure counts. Run it independently in read-only mode against the local database or run the [failure cases](../tests/test_gold_quality.py) and end-to-end tests against fixtures.

```sh
.venv/bin/python -m src.quality.gold
.venv/bin/python -m unittest tests.test_gold_quality tests.test_gold
```

- Each of the seven primary keys must be unique and non-null. An order ID may appear on several lines.
- Channel labels must be `walk_in`, `online` or `phone`.
- All five sales and three review foreign keys must match dimension rows. A zero key must resolve to an actual dimension member.
- Each signed line total must equal the charged unit price times quantity after the percentage discount, rounded once to pennies. The check includes refunds and rejects missing totals.
