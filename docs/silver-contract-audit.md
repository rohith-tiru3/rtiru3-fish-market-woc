# Silver sales contract audit

**24 December 2026 · Module 6 · London (eu-west-2)**

The local and AWS snapshots passed the [version 1 data checks](silver-data-contract.md). Both allow nulls in 21 columns that the contract requires. No required values were missing in either snapshot.

## Reproduce locally

Run from the repository root with the project virtual environment. The [audit script](../scripts/test_silver_contract.py) uses DuckDB 2.0.1 in the verified environment. It opens existing snapshots read-only and builds a fresh comparison table in memory from the training fixtures. It checks the column definitions in the contract, fixed acceptance benchmarks, reference data and [Module 3 identity rules](../scripts/customer_identity.sql).

```bash
# Offline check of lake/silver/sales/sales.duckdb
.venv/bin/python scripts/test_silver_contract.py

# Also compare the latest published AWS run with passing tests
.venv/bin/python scripts/test_silver_contract.py --aws

# Repeat the exact comparison recorded below
.venv/bin/python scripts/test_silver_contract.py --aws \
  --run-id wr_38c265b1dab9824dc1c58d5a1b251fee1f34970517906415ce1da5c29ef25567

# Treat nullable columns and missing Glue registration as failures
.venv/bin/python scripts/test_silver_contract.py --aws --strict
```

If the local database is missing, first run `.venv/bin/python src/transformation/silver_sales.py` with the local bronze files and manifests present. This creates or replaces the local snapshot. The audit itself never rebuilds the stored database.

Use `--local PATH` to select another local database or `--compare PATH` to compare a second offline copy without AWS access. The AWS mode defaults to profile `rtiru-solirius`, region `eu-west-2` and bucket `fish-market-bronze-lake-1ntqfdml130c`. Override with `--profile`, `--region` and `--bucket`. It reads Glue catalog metadata and S3 reports, downloads the selected snapshot into a temporary directory and removes it on exit. No Glue jobs start. Keep downloaded sales data private.

Exit code 0 means the selected checks passed. Data differences, missing inputs and execution errors return a nonzero code. By default, nullability and Glue registration differences produce warnings. With `--strict` the current local audit fails with 21 warnings. The combined audit fails with 43 (21 per copy plus one catalog warning). The fixed counts apply only to this training dataset.

## Recorded results

The local lake initially lacked a silver database. It was built from committed bronze files. The AWS comparison used the published S3 DuckDB snapshot for logical date 7 July 2024, identified by the pinned run above.

| Check | Contract or benchmark | Local | AWS |
|---|---:|---:|---:|
| Matching column names and types | 28 | 28 | 28 |
| Raw lines | 17,005 | 17,005 | 17,005 |
| Accepted lines | 16,901 | 16,901 | 16,901 |
| Distinct sales line IDs | 16,901 | 16,901 | 16,901 |
| Rejected lines | 3 | 3 | 3 |
| Duplicate copies | 101 | 101 | 101 |
| Refunds | 63 | 63 | 63 |
| Tenfold corrections | 72 | 72 | 72 |
| Historical price warnings | 106 | 106 | 106 |
| Both flags | 1 | 1 | 1 |
| Unresolved customer lines | 4 | 4 | 4 |
| Missing required values | 0 | 0 | 0 |
| Invalid domains, totals, references or identity matches | 0 | 0 | 0 |
| Signed net sales | £725,115.99 | £725,115.99 | £725,115.99 |

Orders `FM-007119`, `FM-008769` and `FM-009545` were quarantined for years outside the allowed window. The 106 warnings use the original price list, independent of the Iceberg salmon update.

DuckDB `EXCEPT ALL` compared every row in both directions, preserving duplicate counts. The only excluded field was the execution timestamp `sales_rejected.rejected_at`, which must be populated. No customer details appear in the results.

| Table | Missing from AWS | Extra in AWS |
|---|---:|---:|
| `silver.sales` | 0 | 0 |
| `silver.sales_rejected` | 0 | 0 |
| `silver.sales_duplicates` | 0 | 0 |

## Enforcement gaps

- Both tables enforce the primary key on `sales_line_id`. The other 21 required fields permit nulls in the physical schema. The script lists the affected columns. Add explicit constraints and test invalid writes before enabling strict enforcement.
- The Glue database contained only `silver.prices`. The workflow stores `silver.sales` inside a DuckDB file in S3. Direct Athena access would require publishing a compatible format and registering the table.
- The original audit found the identity parity test blocked by a missing SQL file. The query was restored from commit `853cf9f` and the five silver sales tests passed. Run them with `.venv/bin/python -m unittest discover -s tests -p test_silver_sales.py`.
