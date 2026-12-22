# Gold data dictionary

The local DuckDB database `lake/gold/market.duckdb` contains two fact tables, five dimensions and four reporting views in the `gold` schema. The counts below describe the 2024–2025 training snapshot.

See the [relationship diagram](gold-er-diagram.md), [table definitions](../src/transformation/gold.sql), [view definitions](../src/transformation/gold_reports.sql) and [report results](gold-reports.md).

## Reading the dictionary

- **PK** marks the primary key. **FK** marks a relationship checked by the [pipeline](../src/quality/gold.py). Join facts to dimensions using the indicated keys. Aggregate sales and reviews separately before comparing them because reviews have no order reference.
- **Allows NULL** reports DuckDB schema metadata. The pipeline enforces additional rules, including a valid dimension match for every fact key. **Nulls** counts actual missing values in this snapshot.
- **History** uses inclusive start and end dates. A null end date means the version is open. Surrogate keys can be renumbered on a full rebuild. Use business IDs to compare versions or refreshes.
- **Money** is in pounds sterling. Net revenue includes discounts and signed refunds. Unit counts refer to the product's selling unit.

## Contents

| Object | Kind | Rows | Grain |
|---|---|---:|---|
| [`gold.fact_sales`](#goldfact_sales) | Base Table | 16,901 | One accepted sale or refund line |
| [`gold.fact_reviews`](#goldfact_reviews) | Base Table | 1,800 | One published review |
| [`gold.dim_date`](#golddim_date) | Base Table | 731 | One calendar day |
| [`gold.dim_store`](#golddim_store) | Base Table | 3 | One store |
| [`gold.dim_channel`](#golddim_channel) | Base Table | 3 | One canonical sales channel |
| [`gold.dim_fish`](#golddim_fish) | Base Table | 20 | One fish per list-price period |
| [`gold.dim_customer`](#golddim_customer) | Base Table | 1,486 | One customer per observed address period |
| [`gold.weekly_sales`](#goldweekly_sales) | View | 6,486 | One active week, fish, store and channel combination |
| [`gold.carp_price_cut`](#goldcarp_price_cut) | View | 2 | One comparison period and list price |
| [`gold.top_20_customers`](#goldtop_20_customers) | View | 20 | One ranked customer in the top 20 |
| [`gold.order_addresses`](#goldorder_addresses) | View | 9,630 | One order and its effective customer version |

## gold.fact_sales

**Grain** — One accepted sale or refund line. Built from deduplicated `silver.sales`. Count distinct orders for order volume and sum line totals for revenue.

| Column | DuckDB type | Allows NULL | Nulls | Definition |
|---|---|---|---:|---|
| `sales_line_id` | `VARCHAR` | No | 0 | **PK**. SHA-256 of the source file digest, a slash and the retained CSV record number. Stable on replay of the same file. |
| `order_id` | `VARCHAR` | Yes | 0 | Order reference in the form `FM-000001`. Multiple lines can share it. |
| `order_date_key` | `INTEGER` | Yes | 0 | **FK** to `dim_date.date_key` for the local order date. |
| `customer_key` | `BIGINT` | Yes | 0 | **FK** to `dim_customer.customer_key` effective on the order date. Zero denotes unresolved identity. |
| `fish_key` | `BIGINT` | Yes | 0 | **FK** to `dim_fish.fish_key` for the list price effective on the order date. |
| `store_key` | `BIGINT` | Yes | 0 | **FK** to `dim_store.store_key` for the selling location. |
| `channel_key` | `INTEGER` | Yes | 0 | **FK** to `dim_channel.channel_key` for the ordering channel. |
| `quantity` | `INTEGER` | Yes | 0 | Signed number of selling units. Positive for sales and negative for refunds. Zero is invalid. |
| `unit_price_gbp` | `DECIMAL(12,2)` | Yes | 0 | Actual price charged per unit before discount. May differ from the historical list price. |
| `discount_pct` | `DECIMAL(5,2)` | Yes | 0 | Percentage points from 0 to 100. A value of 10 means 10% off. A blank source discount becomes zero. |
| `line_total_gbp` | `DECIMAL(16,2)` | Yes | 0 | Signed net amount. Calculate `round(quantity * unit_price_gbp * (1 - discount_pct * 0.01), 2)` once per line, rounding half away from zero. |
| `is_refund` | `BOOLEAN` | Yes | 0 | True exactly when quantity is negative. The signed amount already includes the reversal. |

## gold.fact_reviews

**Grain** — One published review. The latest ingested record per review ID across committed API pages supplies the measures. Photo tags do not multiply rows.

| Column | DuckDB type | Allows NULL | Nulls | Definition |
|---|---|---|---:|---|
| `review_id` | `VARCHAR` | No | 0 | **PK**. Review identifier supplied by the API. |
| `posted_date_key` | `INTEGER` | Yes | 0 | **FK** to `dim_date.date_key` for the posting date. |
| `customer_key` | `BIGINT` | Yes | 0 | **FK** to `dim_customer.customer_key` effective when the review was posted. Includes customers known only from reviews. |
| `fish_key` | `BIGINT` | Yes | 0 | **FK** to `dim_fish.fish_key` effective on the posting date. Zero means no fish was specified. |
| `rating` | `BIGINT` | Yes | 0 | Customer score from 1 to 5. Report the average with the review count. |
| `likes` | `BIGINT` | Yes | 0 | Latest observed number of likes, at least zero. Count once per review. |
| `has_photo` | `BOOLEAN` | Yes | 0 | True when the review contains a photo object. |
| `sentiment_score` | `DECIMAL(5,4)` | Yes | 1,800 | Reserved for future scoring. All values are null because no model has run. |

## gold.dim_date

**Grain** — One calendar day. Generated from the earliest to the latest sale or review, including inactive days.

| Column | DuckDB type | Allows NULL | Nulls | Definition |
|---|---|---|---:|---|
| `date_key` | `INTEGER` | No | 0 | **PK**. Integer date in YYYYMMDD form. |
| `calendar_date` | `DATE` | Yes | 0 | Unique local calendar date. |
| `day_name` | `VARCHAR` | Yes | 0 | English weekday name. |
| `iso_week` | `BIGINT` | Yes | 0 | ISO week number from 1 to 53. Weeks start on Monday. |
| `iso_year` | `BIGINT` | Yes | 0 | ISO week-numbering year. Pair with `iso_week` across calendar year boundaries. |
| `month` | `BIGINT` | Yes | 0 | Calendar month number from 1 to 12. |
| `quarter` | `BIGINT` | Yes | 0 | Calendar quarter from 1 to 4. |
| `year` | `BIGINT` | Yes | 0 | Four-digit calendar year. |

## gold.dim_store

**Grain** — One store. Loaded from `stores.csv`. Type 1 corrections replace previous attributes.

| Column | DuckDB type | Allows NULL | Nulls | Definition |
|---|---|---|---:|---|
| `store_key` | `BIGINT` | No | 0 | **PK**. Generated store identifier used by sales. |
| `store_id` | `VARCHAR` | Yes | 0 | Store business ID from the reference file. |
| `store_name` | `VARCHAR` | Yes | 0 | Canonical store name matched to the sales spreadsheet. |
| `area` | `VARCHAR` | Yes | 0 | Locality of the store. |
| `postcode_district` | `VARCHAR` | Yes | 0 | Outward part of the store postcode. |
| `opened_on` | `DATE` | Yes | 0 | Date the store opened. |

## gold.dim_channel

**Grain** — One canonical sales channel. Fixed lookup after channel normalisation in silver.

| Column | DuckDB type | Allows NULL | Nulls | Definition |
|---|---|---|---:|---|
| `channel_key` | `INTEGER` | No | 0 | **PK**. 1 for walk-in, 2 for online and 3 for phone. |
| `channel` | `VARCHAR` | No | 0 | Unique label. Allowed values are `walk_in`, `online` and `phone`. |

## gold.dim_fish

**Grain** — One fish per list-price period. Type 2 history from `fish_catalogue.json` and `price_list.json`. The 19 price periods are supplemented by an Unspecified member for reviews.

| Column | DuckDB type | Allows NULL | Nulls | Definition |
|---|---|---|---:|---|
| `fish_key` | `BIGINT` | No | 0 | **PK**. Surrogate version identifier. Zero is the Unspecified member. |
| `fish_id` | `VARCHAR` | Yes | 1 | Catalogue business ID shared across versions. Null for Unspecified. |
| `name` | `VARCHAR` | Yes | 0 | Canonical fish name or `Unspecified`. |
| `category` | `VARCHAR` | Yes | 1 | Catalogue group such as Oily, White or Freshwater. |
| `origin` | `VARCHAR` | Yes | 1 | Catalogue description of where the fish is sourced. |
| `unit` | `VARCHAR` | Yes | 1 | Selling unit such as whole fish, fillet pack or pack of 6. |
| `msc_certified` | `BOOLEAN` | Yes | 1 | Marine Stewardship Council certification flag from the catalogue. Null for Unspecified. |
| `list_price_gbp` | `DECIMAL(12,2)` | Yes | 1 | Reference price per selling unit during this period. Null for Unspecified. |
| `valid_from` | `DATE` | Yes | 0 | First date this price applies. The Unspecified member starts on the first calendar day. |
| `valid_to` | `DATE` | Yes | 11 | Last date this price applies, inclusive. Null for an open version. |
| `is_current` | `BOOLEAN` | Yes | 0 | True when the version has no end date. |

## gold.dim_customer

**Grain** — One customer per observed address period. Type 2 history combines silver sales identities and review references. A change in the normalised street or postcode creates a version even if the district stays the same. Missing address observations preserve the last known address. Full contact details remain restricted.

| Column | DuckDB type | Allows NULL | Nulls | Definition |
|---|---|---|---:|---|
| `customer_key` | `BIGINT` | No | 0 | **PK**. Surrogate address version identifier. Zero is the Unknown customer. |
| `customer_id` | `VARCHAR` | Yes | 1 | Stable SHA-256 identity from the [customer matching rule](customer-identity.md) or review reference. Null only for Unknown. Group by this ID for lifetime spend. |
| `postcode_district` | `VARCHAR` | Yes | 572 | Outward postcode derived by dropping the final three characters. Null until an address is known. |
| `valid_from` | `DATE` | Yes | 0 | First day of the address observation or first activity for a customer whose address is initially unknown. |
| `valid_to` | `DATE` | Yes | 901 | Day before the next version starts. Null for the open version. |
| `is_current` | `BOOLEAN` | Yes | 0 | True for the open version of each customer. |

## gold.weekly_sales

**Grain** — One active week, fish, store and channel combination. Aggregates sales across price versions. Weeks without activity for a combination have no row.

| Column | DuckDB type | Allows NULL | Nulls | Definition |
|---|---|---|---:|---|
| `week_start` | `DATE` | Yes | 0 | Monday of the ISO week. |
| `iso_year` | `BIGINT` | Yes | 0 | ISO week-numbering year. |
| `iso_week` | `BIGINT` | Yes | 0 | ISO week within that year. |
| `fish_id` | `VARCHAR` | Yes | 0 | Catalogue business ID across price changes. |
| `fish_name` | `VARCHAR` | Yes | 0 | Canonical product name. |
| `store_id` | `VARCHAR` | Yes | 0 | Store business ID. |
| `store_name` | `VARCHAR` | Yes | 0 | Selling location name. |
| `channel` | `VARCHAR` | Yes | 0 | Canonical ordering channel. |
| `net_units` | `HUGEINT` | Yes | 0 | Sum of signed quantities in the group. |
| `net_revenue_gbp` | `DECIMAL(38,2)` | Yes | 0 | Sum of signed line totals in the group. |

## gold.carp_price_cut

**Grain** — One comparison period and list price. Compares carp (`F05`) around 6 July 2024. Daily averages include days with no sales.

| Column | DuckDB type | Allows NULL | Nulls | Definition |
|---|---|---|---:|---|
| `list_price_gbp` | `DECIMAL(12,2)` | Yes | 0 | Reference price of £35 before the cut or £15 afterwards. |
| `price_period` | `VARCHAR` | Yes | 0 | `before` ends on 5 July 2024. `after` begins on 6 July 2024. |
| `first_day` | `DATE` | Yes | 0 | First calendar date included in the group. |
| `last_day` | `DATE` | Yes | 0 | Last calendar date included in the group. |
| `calendar_days` | `BIGINT` | Yes | 0 | Number of calendar dates used as the daily average denominator. |
| `net_units` | `HUGEINT` | Yes | 0 | Signed carp units sold during the period. |
| `net_revenue_gbp` | `DECIMAL(38,2)` | Yes | 0 | Sum of actual signed carp line totals. |
| `units_per_day` | `DOUBLE` | Yes | 0 | Mean net units per calendar day rounded to three decimal places. |
| `revenue_per_day_gbp` | `DOUBLE` | Yes | 0 | Mean net revenue per calendar day rounded to pennies. |

## gold.top_20_customers

**Grain** — One ranked customer in the top 20. Combines address versions over the available sales history and excludes unresolved identities.

| Column | DuckDB type | Allows NULL | Nulls | Definition |
|---|---|---|---:|---|
| `customer_id` | `VARCHAR` | Yes | 0 | Identified customer business ID shared across address versions. |
| `orders` | `BIGINT` | Yes | 0 | Count of distinct order references for the customer. |
| `expenditure_gbp` | `DECIMAL(38,2)` | Yes | 0 | Sum of signed line totals, including refunds. |
| `spend_rank` | `BIGINT` | Yes | 0 | Position from 1 to 20 by descending expenditure. Customer ID ascending breaks ties. |

## gold.order_addresses

**Grain** — One order and its effective customer version. Collapses repeated sales lines. The [restricted query](../scripts/restricted_order_addresses.sql) can retrieve street details from matching silver records.

| Column | DuckDB type | Allows NULL | Nulls | Definition |
|---|---|---|---:|---|
| `order_id` | `VARCHAR` | Yes | 0 | Order reference from sales. |
| `order_date` | `DATE` | Yes | 0 | Local calendar date of the order. |
| `customer_id` | `VARCHAR` | Yes | 4 | Customer business ID, null when identification was unresolved. |
| `customer_key` | `BIGINT` | Yes | 0 | Historical `dim_customer.customer_key` used by the order. Zero denotes Unknown. |
| `postcode_district` | `VARCHAR` | Yes | 1,039 | Last observed district as of the order date. Null if no address was known. |
| `valid_from` | `DATE` | Yes | 0 | First day the selected customer version applies. |
| `valid_to` | `DATE` | Yes | 8,364 | Last day the selected customer version applies, inclusive. Null for an open version. |
