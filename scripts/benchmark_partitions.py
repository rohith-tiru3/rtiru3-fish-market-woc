"""Compare a single sales Parquet file with the same rows split by order month."""

from pathlib import Path
import re
from statistics import median
from time import perf_counter_ns

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "lake/benchmarks/order_month"
PARTS = OUT / "monthly"
SINGLE = OUT / "single.parquet"
REPORT = ROOT / "docs/partitioning.md"
WARMUPS, RUNS = 5, 50
QUERY = """
SELECT "Store", count(*) AS sales_lines, count(DISTINCT "Order ID") AS orders
FROM {source} {predicate}
GROUP BY "Store"
ORDER BY "Store"
"""


def compare(db, predicate):
    times = {"single_file": [], "monthly": []}
    expected = db.execute(QUERY.format(source="sales", predicate=predicate)).fetchall()
    for i in range(WARMUPS + RUNS):
        for name in reversed(times) if i % 2 else times:
            sql = QUERY.format(source=name, predicate=predicate)
            start = perf_counter_ns()
            result = db.execute(sql).fetchall()
            elapsed = (perf_counter_ns() - start) / 1_000_000
            if result != expected:
                raise ValueError(f"Incorrect aggregate for {name}")
            if i >= WARMUPS:
                times[name].append(elapsed)
    return [median(values) for values in times.values()]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(config={"threads": 1}) as db:
        db.read_csv(
            str(ROOT / "data/raw/fish_market_sales.csv"), all_varchar=True
        ).create_view("raw_sales")
        db.execute("""
            CREATE TEMP TABLE sales AS
            SELECT *, strftime(strptime("Order Date",
                ['%Y-%m-%d %H:%M', '%d/%m/%Y', '%d %b %Y']), '%Y-%m') AS order_month
            FROM raw_sales
        """)
        db.execute("COPY sales TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(SINGLE)])
        db.execute(
            """COPY sales TO ? (FORMAT PARQUET, COMPRESSION ZSTD,
                      PARTITION_BY (order_month), OVERWRITE_OR_IGNORE)""",
            [str(PARTS)],
        )
        db.read_parquet(str(SINGLE)).create_view("single_file")
        files = sorted(PARTS.glob("order_month=*/*.parquet"))
        db.read_parquet(
            str(PARTS / "order_month=*/*.parquet"), hive_partitioning=True
        ).create_view("monthly")
        for name in ("monthly", "single_file"):
            difference = db.execute(f"""
                (FROM sales EXCEPT ALL FROM {name})
                UNION ALL (FROM {name} EXCEPT ALL FROM sales)
                LIMIT 1
            """).fetchone()
            if difference:
                raise ValueError(f"Rows differ in {name}")
        months = db.execute(
            "SELECT order_month, count(*) FROM monthly GROUP BY 1 ORDER BY 1"
        ).fetchall()
        total = sum(n for _, n in months)
        full = compare(db, "")
        july = compare(db, "WHERE order_month = '2024-07'")
        plan = db.execute(
            "EXPLAIN ANALYZE "
            + QUERY.format(source="monthly", predicate="WHERE order_month = '2024-07'")
        ).fetchone()[1]
        scan = re.search(r"Scanning Files: (\d+/\d+)", plan)
        pruning = (
            f"DuckDB scanned {scan[1]} monthly files for July 2024." if scan else ""
        )
    size = SINGLE.stat().st_size
    split = sum(p.stat().st_size for p in files)
    count = len(files)
    sizes = {
        month: sum(
            p.stat().st_size for p in files if p.parent.name == f"order_month={month}"
        )
        for month, _ in months
    }
    detail = "\n".join(f"| {month} | {n:,} | {sizes[month]:,} |" for month, n in months)
    outside = [(m, n) for m, n in months if not "2024-01" <= m <= "2025-12"]
    conclusion = (
        "Keep one Parquet file at this scale. Monthly partitioning costs more space and slows both queries."
        if split > size and full[1] > full[0] and july[1] > july[0]
        else "Compare the storage and timing ratios below against the expected mix of queries before choosing a layout."
    )
    report = f"""# Partitioning sales by order month

The monthly copy contains **{count} Parquet files** across {len(months)} year-month folders, with {total:,} sales lines in total. The original CSV, bronze and silver are unchanged.

## Conclusion

**{conclusion}** {pruning} Each monthly file averages {split / count:,.0f} bytes. At this size, listing and opening small files adds overhead, and each file repeats metadata and compression dictionaries. Revisit partitioning when individual months grow large enough for skipping data to save substantial work.

## Results

| Layout | Files | Total bytes | All months, median ms | July 2024, median ms |
|---|---:|---:|---:|---:|
| Single file | 1 | {size:,} | {full[0]:.3f} | {july[0]:.3f} |
| Monthly | {count} | {split:,} | {full[1]:.3f} | {july[1]:.3f} |

The monthly copy uses {split / size:.2f}× the storage. The elapsed time ratios (monthly divided by single file) are {full[1] / full[0]:.2f}× across all months and {july[1] / july[0]:.2f}× for July 2024. A ratio above 1 means partitioning took longer.

## Why the file count exceeds two years of months

{len(months) - len(outside)} folders cover the expected January 2024 through December 2025 window. Another {len(outside)} folders hold {sum(n for _, n in outside)} out-of-range rows ({", ".join(m for m, _ in outside)}). The benchmark preserves these rows and all original duplicates. The [silver contract](silver-data-contract.md) will quarantine invalid years in Module 6.

## Method

Run `.venv/bin/python scripts/benchmark_partitions.py` from the repository root. The [script](../scripts/benchmark_partitions.py) creates `lake/benchmarks/order_month/single.parquet` and `lake/benchmarks/order_month/monthly/order_month=YYYY-MM/*.parquet`.

Both copies use Zstandard and expose the same 16 original string columns plus `order_month`. The single file stores that key, while the monthly copy derives it from Hive-style folder names. The benchmark parses the three source date formats once and checks both copies against the CSV in both directions with `EXCEPT ALL`.

DuckDB {duckdb.__version__} used one thread on local storage. Each query ran {WARMUPS} warm-ups and {RUNS} timed repetitions per layout with alternating execution order. Timings include fetching results. Each result matched the source aggregate. File creation and validation were outside the timed section. These measurements do not include S3 or Athena latency.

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
{detail}
"""
    REPORT.write_text(report, encoding="utf-8")
    print(report.split("## Why")[0])


if __name__ == "__main__":
    main()
