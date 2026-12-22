# Customer identity

The tested rule produces **899 sales customer IDs** across 17,001 of 17,005 raw sales lines. Reviews add one distinct reference, giving **900 IDs across both sources**. Four sales lines remain unresolved. These counts describe identities supported by the available records. Shared or changed email addresses can make the actual number of people different.

## Matching rule

Build the lookup tables from sales rows with an email. Trim and lowercase email, retain only phone digits including leading zeroes, uppercase postcodes and remove whitespace, and lowercase names after trimming and collapsing spaces. Treat empty values as missing.

| Priority | Evidence | How to assign customer_id | Raw sales rows |
|---|---|---|---:|
| 1 | Email | SHA-256 of the normalised email, compatible with review `customer_ref` | 16,498 |
| 2 | Phone | Reuse the email ID linked to the phone if exactly one exists | 494 |
| 3 | Name and postcode | Reuse the only email ID associated with both fields | 5 |
| 4 | Another line on the order | Require one normalised name across the order and exactly one ID supported by email or phone | 4 |
| 5 | Insufficient evidence | Leave the ID null and flag the row for review | 4 |

Reusing an existing ID prevents a customer with intermittent missing email from receiving a second phone-based ID. The 494 phone matches correspond to 330 existing customers. No populated phone or name/postcode pair mapped to multiple emails in this extract. Route conflicting evidence to review. Treat the nine matches in steps 3 and 4 as inferred and retain their match method.

## Ambiguity

**80 normalised names** span 164 distinct email IDs and 3,063 sales rows. A name collision alone does not make a line unresolved when other evidence identifies the customer. Never assign by name alone, even when the extract contains only one known email for that name.

These are all 13 lines missing both email and phone. CSV record numbers include the header as record 1 and refer to the original file before deduplication.

| CSV row | Order ID | Email IDs seen for this name | Decision |
|---:|---|---:|---|
| 70 | FM-000040 | 1 | Same order |
| 2,806 | FM-001600 | 1 | **Unresolved** |
| 3,187 | FM-001809 | 2 | Same order |
| 4,074 | FM-002317 | 2 | Name and postcode |
| 4,706 | FM-002664 | 1 | **Unresolved** |
| 4,710 | FM-002667 | 1 | Same order |
| 5,922 | FM-003368 | 1 | Name and postcode |
| 7,393 | FM-004207 | 1 | **Unresolved** |
| 7,952 | FM-004523 | 1 | Name and postcode |
| 8,232 | FM-004678 | 1 | **Unresolved** |
| 9,193 | FM-005212 | 1 | Same order |
| 13,124 | FM-007411 | 2 | Name and postcode |
| 13,820 | FM-007797 | 2 | Name and postcode |

Each unresolved order has one line and no postcode. Keep the sale under the Unknown customer dimension member for revenue reporting. Exclude Unknown from the distinct customer count.

## Reviews and history

Of 1,800 reviews, 1,798 match a sales customer. Reviews `R00377` and `R00996` share one unmatched reference. Keep that reference as a review-only ID. A match identifies the customer, never a particular purchase. The event stream contains no customer reference.

Keep `customer_id` stable across address changes. Assign a separate `customer_key` to each address version in the [gold schema](gold-er-diagram.md). Count distinct customer IDs across versions. Keep the contact lookup restricted since email hashes remain linkable.

## Reproduce

Run the [DuckDB identity checks](../scripts/customer_identity.sql) from the repository root.

```sh
duckdb -bail -markdown :memory: < scripts/customer_identity.sql
```

To inspect all 3,063 lines with shared names, run `.read scripts/customer_identity.sql` in a fresh DuckDB session, then execute the following query.

```sql
SELECT csv_row, order_id, name_matches, match_method
FROM resolved_sales
WHERE name_matches > 1
ORDER BY csv_row;
```

## Silver sales results

The [silver transformation](../src/transformation/silver_sales.sql) builds its lookup evidence before rejecting invalid lines. It retains one copy of each exact duplicate because repetition cannot change the distinct matches. Each fallback reuses the SHA-256 ID of a matching normalised email. Conflicting evidence goes to quarantine.

| Match method | Accepted lines |
|---|---:|
| Email | 16,395 |
| Phone | 493 |
| Name and postcode | 5 |
| Same order | 4 |
| Unresolved | 4 |
| Total | 16,901 |

The 16,897 resolved lines represent 899 distinct IDs. Source records 2806, 4706, 7393 and 8232 retain a null customer ID and contribute to revenue. The [parity test](../tests/test_silver_sales.py) compares both the ID and match method for every accepted source record with the Module 3 query.

```sql
SELECT match_method, count(*) AS sales_lines, count(customer_id) AS resolved_lines
FROM silver.sales
GROUP BY match_method
ORDER BY sales_lines DESC;
```
