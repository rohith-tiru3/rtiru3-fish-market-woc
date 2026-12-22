# Partitioning sales by order month

The monthly copy contains **27 Parquet files** across 27 year-month folders, with 17,005 sales lines in total. The original CSV, bronze and silver are unchanged.

## Conclusion

**Keep one Parquet file at this scale. Monthly partitioning costs more space and slows both queries.** DuckDB scanned 1/27 monthly files for July 2024. Each monthly file averages 17,770 bytes. At this size, listing and opening small files adds overhead, and each file repeats metadata and compression dictionaries. Revisit partitioning when individual months grow large enough for skipping data to save substantial work.

## Results

| Layout | Files | Total bytes | All months, median ms | July 2024, median ms |
|---|---:|---:|---:|---:|
| Single file | 1 | 257,416 | 1.241 | 0.666 |
| Monthly | 27 | 479,791 | 3.437 | 1.185 |

The monthly copy uses 1.86× the storage. The elapsed time ratios (monthly divided by single file) are 2.77× across all months and 1.78× for July 2024. A ratio above 1 means partitioning took longer.

## Why the file count exceeds two years of months

24 folders cover the expected January 2024 through December 2025 window. Another 3 folders hold 3 out-of-range rows (2052-07, 2052-11, 2052-12). The benchmark preserves these rows and all original duplicates. The [silver contract](silver-data-contract.md) will quarantine invalid years in Module 6.

## Method

Run `.venv/bin/python scripts/benchmark_partitions.py` from the repository root. The [script](../scripts/benchmark_partitions.py) creates `lake/benchmarks/order_month/single.parquet` and `lake/benchmarks/order_month/monthly/order_month=YYYY-MM/*.parquet`.

Both copies use Zstandard and expose the same 16 original string columns plus `order_month`. The single file stores that key, while the monthly copy derives it from Hive-style folder names. The benchmark parses the three source date formats once and checks both copies against the CSV in both directions with `EXCEPT ALL`.

DuckDB 2.0.1 used one thread on local storage. Each query ran 5 warm-ups and 50 timed repetitions per layout with alternating execution order. Timings include fetching results. Each result matched the source aggregate. File creation and validation were outside the timed section. These measurements do not include S3 or Athena latency.

```sql
SELECT "Store", count(*) AS sales_lines, count(DISTINCT "Order ID") AS orders
FROM monthly
WHERE order_month = '2024-07'
GROUP BY "Store"
ORDER BY "Store";
```

The all-months query omits the WHERE clause. The baseline uses `single_file` in place of `monthly`.

## Partition inventory

| Order month | Sales lines | Bytes |
|---|---:|---:|
| 2024-01 | 597 | 17,275 |
| 2024-02 | 510 | 15,968 |
| 2024-03 | 745 | 20,828 |
| 2024-04 | 667 | 18,481 |
| 2024-05 | 607 | 17,859 |
| 2024-06 | 610 | 17,690 |
| 2024-07 | 642 | 18,295 |
| 2024-08 | 688 | 19,209 |
| 2024-09 | 510 | 15,765 |
| 2024-10 | 635 | 17,860 |
| 2024-11 | 631 | 18,047 |
| 2024-12 | 981 | 25,203 |
| 2025-01 | 706 | 20,213 |
| 2025-02 | 619 | 17,815 |
| 2025-03 | 856 | 22,434 |
| 2025-04 | 779 | 20,840 |
| 2025-05 | 737 | 20,662 |
| 2025-06 | 682 | 19,594 |
| 2025-07 | 748 | 20,143 |
| 2025-08 | 742 | 20,396 |
| 2025-09 | 686 | 19,516 |
| 2025-10 | 754 | 20,658 |
| 2025-11 | 670 | 19,041 |
| 2025-12 | 1,200 | 28,838 |
| 2052-07 | 1 | 2,387 |
| 2052-11 | 1 | 2,377 |
| 2052-12 | 1 | 2,397 |
