"""Compare local sales CSV and Parquet scans with one DuckDB thread."""

import csv
import platform
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import duckdb

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data/raw/fish_market_sales.csv"
PARQUET = ROOT / "lake/benchmarks/fish_market_sales.parquet"
REPORT = ROOT / "docs/csv-vs-parquet.md"
QUERY = """
SELECT "Store", COUNT(*) AS sales_lines, COUNT(DISTINCT "Order ID") AS orders
FROM {source}
GROUP BY "Store"
ORDER BY "Store"
"""
WARMUPS = 5
RUNS = 50


def main():
    PARQUET.parent.mkdir(parents=True, exist_ok=True)
    with CSV.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        header = next(reader)
        # The source uses empty fields for missing values.
        expected = [tuple(value if value else None for value in row) for row in reader]

    with duckdb.connect(config={"threads": 1}) as db:
        # Supply the schema to avoid charging CSV for repeated type inference.
        db.read_csv(
            str(CSV),
            header=True,
            auto_detect=False,
            delimiter=",",
            columns=dict.fromkeys(header, "VARCHAR"),
        ).create_view("raw_csv")
        db.table("raw_csv").write_parquet(str(PARQUET), compression="zstd")
        parquet = db.read_parquet(str(PARQUET))
        if parquet.columns != header or any(str(t) != "VARCHAR" for t in parquet.types):
            raise ValueError("Parquet header or column types changed")
        if parquet.fetchall() != expected:
            raise ValueError("Parquet values or row order differ from the CSV")
        parquet.create_view("raw_parquet")
        print(
            f"DuckDB {duckdb.__version__}: {len(expected):,} rows, {len(header)} VARCHAR columns verified"
        )

        times = {"raw_csv": [], "raw_parquet": []}
        reference = None
        for i in range(WARMUPS + RUNS):
            for source in list(times) if i % 2 == 0 else list(reversed(times)):
                sql = QUERY.format(source=source)
                start = perf_counter_ns()
                result = db.execute(sql).fetchall()
                elapsed = (perf_counter_ns() - start) / 1_000_000
                if reference is None:
                    reference = result
                if result != reference:
                    raise ValueError(f"Aggregate mismatch for {source}")
                if i >= WARMUPS:
                    times[source].append(elapsed)

    print(reference)
    record_run(len(expected), len(header), reference, times)


def record_run(rows, columns, results, times):
    timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    csv_size, parquet_size = CSV.stat().st_size, PARQUET.stat().st_size
    csv_ms, parquet_ms = median(times["raw_csv"]), median(times["raw_parquet"])
    reduction = 1 - parquet_size / csv_size
    speedup = csv_ms / parquet_ms

    history = ""
    if REPORT.exists():
        _, marker, history = REPORT.read_text(encoding="utf-8").partition(
            "## Run history\n"
        )
        if not marker:
            raise ValueError(f"Missing run history heading in {REPORT}")
    if not history.strip():
        history = """
| Run (UTC) | Rows | CSV bytes | Parquet bytes | Size reduction | CSV median (ms) | Parquet median (ms) | Speedup |
|---|---:|---:|---:|---:|---:|---:|---:|"""
    entry = (
        f"| {timestamp} | {rows:,} | {csv_size:,} | {parquet_size:,} | "
        f"{reduction:.2%} | {csv_ms:.3f} | {parquet_ms:.3f} | {speedup:.2f}× |"
    )
    stores = []
    for store, lines, orders in results:
        label = str(store).replace("|", r"\|").replace("\n", " ")
        stores.append(f"| {label} | {lines:,} | {orders:,} |")
    report = f"""# CSV vs Parquet for fish market sales

## Latest run

Measured at {timestamp} using DuckDB {duckdb.__version__} on {platform.system()} {platform.machine()}.

| Format | File size (bytes) | Median query time |
|---|---:|---:|
| Original CSV | {csv_size:,} | {csv_ms:.3f} ms |
| Parquet with Zstandard | {parquet_size:,} | {parquet_ms:.3f} ms |

**Size reduction** {reduction:.2%} ({csv_size - parquet_size:,} bytes saved). **Query speedup** {speedup:.2f}× (CSV median divided by Parquet median).

## Aggregate query

The benchmark runs this query against both file-backed views, replacing `raw_csv` with `raw_parquet` for the second format.

```sql
{QUERY.format(source="raw_csv").strip()};
```

Both formats returned identical results on every execution.

| Store | Sales lines | Distinct orders |
|---|---:|---:|
{chr(10).join(stores)}

## Reproduce the comparison

Run the [benchmark](../scripts/benchmark_sales.py) from the repository root. Each successful run refreshes this report and adds one row to the history.

```bash
.venv/bin/python scripts/benchmark_sales.py
```

- The script converts `{CSV.relative_to(ROOT)}` to `{PARQUET.relative_to(ROOT)}` outside the managed lake layers.
- It verifies all {columns} VARCHAR columns and {rows:,} rows against Python's CSV reader. Empty fields represent nulls. Formatting, row order and duplicates are preserved.
- DuckDB uses one thread and warm local caches. Each format has {WARMUPS} warm-ups and {RUNS} timed queries, alternating execution order. Timing includes execution and result retrieval. Conversion, validation and view creation are excluded. The CSV schema is supplied explicitly.
- Parquet can read just the two required columns. This comparison includes compression and does not measure S3 latency.

## Run history
{history.rstrip()}
{entry}
"""
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    temp = REPORT.with_suffix(".md.tmp")
    temp.write_text(report, encoding="utf-8")
    temp.replace(REPORT)
    print(f"{CSV.name}: {csv_size:,} bytes, median {csv_ms:.3f} ms")
    print(f"{PARQUET.name}: {parquet_size:,} bytes, median {parquet_ms:.3f} ms")
    print(f"Size reduction: {reduction:.2%}")
    print(f"Median speedup: {speedup:.2f}x")
    print(f"Updated {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
