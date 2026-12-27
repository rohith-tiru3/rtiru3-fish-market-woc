# Silver sales data contract

Version 1 covers `silver.sales` for [Module 6](../modules/06-transformation.md). One row represents one accepted sale or refund line from `data/raw/fish_market_sales.csv`. Order creation events are outside this table. The primary key is `sales_line_id`. Multiple lines can share an order ID.

## Column contract

Types use DuckDB SQL. “No” means NOT NULL after cleaning. Read all 16 source fields as text, preserve their original values in bronze, then trim whitespace and convert empty strings to null. Unless explicitly marked as a correction or warning, a failed rule rejects the row.

### Line identity and time

| Column | Type | Nullable | Allowed values | Source and rule |
|---|---|---|---|---|
| `sales_line_id` | VARCHAR | No | Unique, 64 lowercase hexadecimal characters | SHA-256 of the source file digest, a slash and the retained decimal record number. Reuse on replay. |
| `source_file_id` | VARCHAR | No | 64 lowercase hexadecimal characters | SHA-256 of the original file bytes. Preserve the same ID when reloading identical content. |
| `source_row_number` | BIGINT | No | Integer ≥ 2 | CSV record ordinal before filtering, with the header counted as record 1. Unique within the file. |
| `order_id` | VARCHAR | No | Full match `FM-[0-9]{6}` | Trim Order ID and uppercase. Preserve leading zeroes. |
| `ordered_at` | TIMESTAMP | No | Valid local date and time within the batch window | Parse Order Date using the formats below. Use midnight for date-only values. Never infer a corrected year. |
| `time_known` | BOOLEAN | No | true or false | True only if the source supplied a time. Exclude false rows from hourly analysis. |

Parse strictly as `%Y-%m-%d %H:%M`, `%d/%m/%Y` or `%d %b %Y` (English abbreviated month). Slash dates are day-first. The current file covers 1 January 2024 through 31 December 2025 inclusive. Configure that window per batch. Derive the order date with `CAST(ordered_at AS DATE)`.

### Customer and delivery

| Column | Type | Nullable | Allowed values | Source and rule |
|---|---|---|---|---|
| `customer_name` | VARCHAR | No | Nonempty normalised text | Lowercase Customer Name, trim and collapse whitespace. Never use a name alone to identify a customer. |
| `email` | VARCHAR | Yes | One @, nonempty local part, dotted domain, no whitespace | Lowercase Email. Reject malformed populated values. |
| `phone` | VARCHAR | Yes | 11 digits for this domestic feed | Remove spaces, parentheses and hyphens from Phone. Retain leading zeroes. |
| `customer_id` | VARCHAR | Yes | 64 lowercase hexadecimal characters or null | Apply the [identity rule](customer-identity.md) using the complete batch before filtering. Null only for unresolved matches. |
| `match_method` | VARCHAR | No | `email`, `phone`, `name and postcode`, `same order`, `unresolved` | Record the winning evidence in priority order. Quarantine conflicting identities. Keep unresolved sales for revenue reporting. |
| `delivery_address` | VARCHAR | Yes | Nonempty text when present | Trim Delivery Address and collapse whitespace. Preserve house numbers and punctuation. Required for online and phone orders. |
| `postcode` | VARCHAR | Yes | Full match `[A-Z0-9]{5,7}` when present | Uppercase Postcode and remove whitespace. Required for online and phone orders. This is a format check only. |

On walk-ins, address and postcode must be both present or both absent. Missing delivery details must never erase an existing customer address. Restrict access to contact and address fields, including rejected records. A null customer ID maps to the Unknown member in gold.

### Product, store and channel

| Column | Type | Nullable | Allowed values | Source and rule |
|---|---|---|---|---|
| `fish_id` | VARCHAR | No | One existing catalogue ID | Resolve Fish through the alias rules below and require exactly one match in `fish_catalogue.json`. |
| `fish_name` | VARCHAR | No | Catalogue name for `fish_id` | Copy the canonical catalogue spelling after lookup. |
| `store_id` | VARCHAR | No | One existing store ID | Match trimmed Store to `stores.csv.store_name` ignoring case. Reject missing or ambiguous matches. |
| `sales_channel` | VARCHAR | No | `walk_in`, `online`, `phone` | Use the channel mapping below. Reject unknown labels. |
| `payment_method` | VARCHAR | No | `card`, `cash`, `invoice` | Lowercase Payment Method. |
| `notes` | VARCHAR | Yes | Nonempty text when present | Preserve trimmed Notes per line, including refund markers. |

For lookup only, lowercase labels, trim and collapse whitespace. Match canonical fish names directly. Maintain the following additional aliases in a lookup table.

| Input | Canonical output |
|---|---|
| samon | Salmon |
| makerel | Mackerel |
| seabass | Sea Bass |
| tuna fish | Tuna |
| sardine | Sardines |
| hadock | Haddock |
| walk-in, walk in, walk_in, store | `walk_in` |
| online, website, web | `online` |
| phone, telephone, phone order | `phone` |

### Quantities, prices and reconciliation

| Column | Type | Nullable | Allowed values | Source and rule |
|---|---|---|---|---|
| `quantity` | INTEGER | No | Signed integer other than zero | Parse Quantity strictly. Reject fractions before casting. |
| `is_refund` | BOOLEAN | No | true or false | True exactly when quantity is negative. Require agreement with the case-insensitive Notes marker `Refund`. |
| `unit_price_gbp` | DECIMAL(12,2) | No | Greater than zero | Parse Unit Price. Keep the actual charge even when it differs from list price. |
| `discount_pct` | DECIMAL(5,2) | No | 0 to 100 inclusive | Blank Discount means zero. Otherwise require a percentage with at most two decimal places. Store `10%` as 10.00. |
| `reported_line_total_gbp` | DECIMAL(16,2) | No | Signed GBP amount | Parse Line Total and preserve its numeric value before correction. |
| `line_total_gbp` | DECIMAL(16,2) | No | Exact calculated amount | Calculate from signed quantity, charged price and discount using the rule below. |
| `total_corrected` | BOOLEAN | No | true or false | True only for the documented tenfold correction. |
| `list_price_gbp` | DECIMAL(12,2) | No | Greater than zero | Require exactly one effective price in `price_list.json` for this fish and order date. |
| `price_mismatch` | BOOLEAN | No | true or false | True exactly when the charged unit price differs from the effective list price. Retain and flag for review. |

Strip one optional leading £ before parsing money. Require a decimal number with at most two fractional digits. Reject invalid strings and overflow. Use decimal arithmetic throughout and round once, half away from zero, to pennies.

```sql
round(quantity * unit_price_gbp * (1 - discount_pct * 0.01), 2)
```

1. If the reported total equals the calculated total, accept it unchanged.
2. If the calculated total is nonzero and the reported total is exactly ten times that amount, use the calculated total and set `total_corrected = true`. This exception covers the [observed tenfold errors](profiling.md). Quarantine all other discrepancies.
3. Look up the list price using `valid_from <= order_date` and `(valid_to IS NULL OR order_date <= valid_to)`. A different charged price is a warning. A missing or overlapping price period is a rejection. Carp must resolve to £35 on 5 July 2024 and £15 on 6 July 2024.

## Processing and rejection rules

1. Assign lineage before sorting. Compare all 16 original fields for exact duplicates within a file. Retain the lowest record number. Log each extra copy and its retained key in `silver.sales_duplicates`. Do not deduplicate on order ID or product alone.
2. Apply parsing and lookup rules to retained rows. Check that lines in an order agree on calendar date, store, channel, payment method and resolved customer when known. Exclude individually invalid lines before checking siblings. Quarantine remaining conflicting groups without guessing a winner.
3. Write each failed line once to `silver.sales_rejected` with its line ID, file ID, record number, raw payload, rejection timestamp and a nonempty list of reason codes. Examples include `INVALID_DATE`, `YEAR_OUT_OF_RANGE`, `UNKNOWN_FISH`, `INVALID_CHANNEL`, `IDENTITY_CONFLICT`, `ORDER_CONFLICT`, `TOTAL_MISMATCH` and `PRICE_PERIOD_ERROR`. Include the failing field for each violation.
4. Make accepted, rejected and duplicate records mutually exclusive. Reprocessing the same file must reproduce the same keys, classifications and counts without appending copies.

## Module 6 acceptance tests

For this snapshot, reconcile **17,005 raw = 16,901 accepted + 3 rejected + 101 extra copies**. These are expected results for the rules above. The three year errors affect orders `FM-007119`, `FM-008769` and `FM-009545`.

| Check on accepted rows | Expected |
|---|---:|
| Distinct sales line IDs | 16,901 |
| Tenfold totals corrected | 72 |
| Historical price warnings | 106 |
| Lines with both flags | 1 |
| Refund lines | 63 |
| Sum of signed corrected totals | £725,115.99 |
| Missing required values, invalid domains or unmatched reference keys | 0 |
| Recalculated totals differing from `line_total_gbp` | 0 |

The [raw profile](profiling.md) includes duplicate refunds and retains out-of-period lines in its arithmetic comparison. The silver benchmark excludes both. Recalculate the counts for new batches while keeping the integrity and reconciliation tests.

## Run the local silver pipeline

From the repository root, after local bronze file ingestion, run the [Python runner](../src/transformation/silver_sales.py). It executes the [DuckDB transformation](../src/transformation/silver_sales.sql). The verified run used DuckDB 2.0.1.

```sh
.venv/bin/python src/transformation/silver_sales.py --start 2024-01-01 --end 2025-12-31
.venv/bin/python -m unittest tests.test_silver_sales
duckdb lake/silver/sales/sales.duckdb
```

The runner selects the latest successfully committed local file for each dataset, verifies its SHA-256 checksum and checks the sales count against the manifest. It replaces the four local tables in one transaction. Use this for complete sales snapshots. An incremental input would replace prior sales. Keep the database private because it contains customer details and rejected payloads. This command leaves AWS unchanged.

Inspect the result in DuckDB.

```sql
SELECT count(*) AS accepted, sum(is_refund) AS refunds,
       sum(total_corrected) AS corrections, sum(price_mismatch) AS price_warnings,
       sum(line_total_gbp) AS signed_total_gbp
FROM silver.sales;

SELECT reasons, count(*) AS rejected FROM silver.sales_rejected GROUP BY reasons;
SELECT count(*) AS extra_copies FROM silver.sales_duplicates;
SELECT * FROM silver.fish_aliases ORDER BY input_name;
```

The local bronze run matched every count and amount in the acceptance table above. Four accepted lines have unresolved identities and remain in revenue totals. The 106 price warnings compare charges against the original bronze price periods. The separate Iceberg salmon update exercise does not change this reference.

### Audit quarantine

Before committing, the runner checks both the total count and the identity of every source line across accepted, rejected and duplicate records. A missing outcome fails the transaction even if an extra copy elsewhere balances the count. A rejection without a raw payload, timestamp or nonempty list of `CODE:field` reasons also fails the transaction. The last committed snapshot remains available on failure.

Inspect each violation without displaying customer contact details. A line can have several reasons, so count rejected lines directly from `silver.sales_rejected` before expanding the list.

```sql
SELECT source_row_number, raw_payload ->> 'Order ID' AS order_id,
       raw_payload ->> 'Order Date' AS original_date,
       unnest(reasons) AS violation
FROM silver.sales_rejected
ORDER BY source_row_number;
```
