# Iceberg updates and time travel

## 1. Initial load

The [silver pipeline](../src/transformation/silver_prices.py) created `silver.prices` in Athena from the committed bronze `price_list.json` using a single `CREATE TABLE AS SELECT`. This populated all 19 price periods in snapshot `5186791070516463334`. The pipeline verified them against the source before the update. Inserting them again would duplicate the history.

## 2. Change one price

The training change affects the open salmon price period that began on 1 June 2025. The dates describe business validity. Iceberg snapshots record the separate history of edits to the table.

The pipeline ran the following SQL through `SilverPipelineRole`. The action requires the expected snapshot ID and an exact match to the original rows. The price predicate prevents applying the same adjustment twice.

```sql
UPDATE silver.prices
SET price_gbp = DECIMAL '14.00'
WHERE fish_id = 'F07' AND valid_from = DATE '2025-06-01'
  AND valid_to IS NULL AND price_gbp = DECIMAL '13.50';
```

## 3. List snapshots

```sql
SELECT committed_at, snapshot_id, parent_id, operation
FROM silver."prices$snapshots"
ORDER BY committed_at;
```

| Committed at (UTC) | Snapshot ID | Parent ID | Operation |
|---|---|---|---|
| 2026-12-23 12:00:51.818 | `5186791070516463334` | NULL | append |
| 2026-12-23 12:08:55.567 | `7967910654902850943` | `5186791070516463334` | overwrite |

Athena query `fc004cbb-c019-4eb4-b9fc-53394cb11e49` performed the update. Iceberg recorded the operation as `overwrite`. Both snapshots contain 19 rows.

## 4. Query the version before the change

Run these read-only queries separately in Athena in London (`eu-west-2`).

```sql
SELECT fish_id, fish, price_gbp, valid_from, valid_to
FROM silver.prices FOR VERSION AS OF 5186791070516463334
WHERE fish_id = 'F07'
ORDER BY valid_from;
```

```sql
SELECT fish_id, fish, price_gbp, valid_from, valid_to
FROM silver.prices
WHERE fish_id = 'F07'
ORDER BY valid_from;
```

| Valid from | Valid to | Original GBP | After update GBP |
|---|---|---:|---:|
| 2024-01-01 | 2024-12-31 | 12.00 | 12.00 |
| 2025-01-01 | 2025-05-31 | 12.60 | 12.60 |
| 2025-06-01 | NULL | 13.50 | 14.00 |

The pipeline compared the complete historical result with bronze and the complete current result with the expected one-row change. All 18 other rows matched. The bronze file is unchanged. For a reproducible post-update comparison after future edits, add `FOR VERSION AS OF 7967910654902850943` after the second query's table name. Both historical reads require the relevant snapshots to be retained.

## 5. Schema evolution

After deploying the updated silver Lambda, invoke it with `{"action":"add_promotion"}`. The pipeline checks the existing table and skips the DDL if the Boolean column already exists.

```sql
ALTER TABLE silver.prices ADD COLUMNS (is_promotion BOOLEAN);
```

Iceberg updates the schema in metadata. Existing data files lack the new field, so old rows read as `NULL` (promotion status unknown). A value of `FALSE` means a confirmed regular price. The migration leaves existing prices unchanged and does not backfill a default.

```sql
SELECT count(*) AS total_rows,
       count(*) - count(is_promotion) AS null_promotions
FROM silver.prices;
```

The expected first-run result for the training table is 19 rows and 19 nulls. This result awaits live verification. The Lambda checks the row count and returns both counts on each run.
