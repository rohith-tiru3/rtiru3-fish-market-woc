# CSV vs Parquet for fish market sales

## Latest run

Measured at 2026-12-24T14:36:48.240+00:00 using DuckDB 2.0.1 on Darwin arm64.

| Format | File size (bytes) | Median query time |
|---|---:|---:|
| Original CSV | 2,474,526 | 3.643 ms |
| Parquet with Zstandard | 256,777 | 1.114 ms |

**Size reduction** 89.62% (2,217,749 bytes saved). **Query speedup** 3.27× (CSV median divided by Parquet median).

## Aggregate query

The benchmark runs this query against both file-backed views, replacing `raw_csv` with `raw_parquet` for the second format.

```sql
SELECT "Store", COUNT(*) AS sales_lines, COUNT(DISTINCT "Order ID") AS orders
FROM raw_csv
GROUP BY "Store"
ORDER BY "Store";
```

Both formats returned identical results on every execution.

| Store | Sales lines | Distinct orders |
|---|---:|---:|
| Archway Shop | 7,707 | 4,363 |
| City Stall | 4,973 | 2,831 |
| Riverside Shop | 4,325 | 2,437 |

## Reproduce the comparison

Run the [benchmark](../scripts/benchmark_sales.py) from the repository root. Each successful run refreshes this report and adds one row to the history.

```bash
.venv/bin/python scripts/benchmark_sales.py
```

- The script converts `data/raw/fish_market_sales.csv` to `lake/benchmarks/fish_market_sales.parquet` outside the managed lake layers.
- It verifies all 16 VARCHAR columns and 17,005 rows against Python's CSV reader. Empty fields represent nulls. Formatting, row order and duplicates are preserved.
- DuckDB uses one thread and warm local caches. Each format has 5 warm-ups and 50 timed queries, alternating execution order. Timing includes execution and result retrieval. Conversion, validation and view creation are excluded. The CSV schema is supplied explicitly.
- Parquet can read just the two required columns. This comparison includes compression and does not measure S3 latency.

## Run history

| Run (UTC) | Rows | CSV bytes | Parquet bytes | Size reduction | CSV median (ms) | Parquet median (ms) | Speedup |
|---|---:|---:|---:|---:|---:|---:|---:|
| Initial run 1 | 17,005 | 2,474,526 | 256,777 | 89.62% | 4.226 | 1.497 | 2.82× |
| Initial run 2 | 17,005 | 2,474,526 | 256,777 | 89.62% | 3.633 | 1.105 | 3.29× |
| 2026-12-23T11:56:13.718+00:00 | 17,005 | 2,474,526 | 256,777 | 89.62% | 4.200 | 1.472 | 2.85× |
| 2026-12-23T11:56:14.271+00:00 | 17,005 | 2,474,526 | 256,777 | 89.62% | 4.585 | 1.759 | 2.61× |
| 2026-12-23T11:57:09.772+00:00 | 17,005 | 2,474,526 | 256,777 | 89.62% | 3.649 | 1.158 | 3.15× |
| 2026-12-24T14:36:32.591+00:00 | 17,005 | 2,474,526 | 256,777 | 89.62% | 3.701 | 1.188 | 3.11× |
| 2026-12-24T14:36:48.240+00:00 | 17,005 | 2,474,526 | 256,777 | 89.62% | 3.643 | 1.114 | 3.27× |
