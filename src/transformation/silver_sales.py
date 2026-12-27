"""Build a local DuckDB silver snapshot from committed bronze files."""

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

import duckdb

SOURCES = ("fish_market_sales", "fish_catalogue", "stores", "price_list")


def bronze_files(lake):
    latest = {}
    for path in (lake / "_metadata/manifests").rglob("manifest.json"):
        batch = json.loads(path.read_text())
        if batch["status"] != "SUCCESS" or batch["source_type"] != "files":
            continue
        for entry in batch["files"]:
            name = entry["dataset"]
            if name in SOURCES and entry["ingested_at"] > latest.get(name, {}).get(
                "ingested_at", ""
            ):
                latest[name] = entry
    files = {}
    for name in SOURCES:
        if name not in latest:
            raise ValueError(f"No committed bronze file for {name}")
        entry = latest[name]
        path = lake / entry["destination"]
        if not path.resolve().is_relative_to((lake / "bronze/files" / name).resolve()):
            raise ValueError(f"Unexpected path for {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError(f"Checksum mismatch for {name}")
        files[name] = path
    return files, latest["fish_market_sales"]["record_count"]


def verify_outcomes(db):
    """Equal totals alone can hide a missing row and a double-counted row."""
    missing = db.execute("""
        WITH outcomes AS (
            SELECT sales_line_id, source_file_id, source_row_number FROM silver.sales
            UNION ALL
            SELECT sales_line_id, source_file_id, source_row_number FROM silver.sales_rejected
            UNION ALL
            SELECT sales_line_id, source_file_id, source_row_number FROM silver.sales_duplicates
        )
        SELECT sales_line_id, source_file_id, source_row_number FROM source_lines
        EXCEPT ALL
        SELECT * FROM outcomes
        LIMIT 1
    """).fetchone()
    if missing:
        raise ValueError(f"Missing sales outcome for source row {missing[2]}")
    invalid = db.execute("""
        SELECT source_row_number FROM silver.sales_rejected
        WHERE raw_payload IS NULL OR rejected_at IS NULL
           OR coalesce(len(reasons), 0) = 0
           OR len(list_filter(reasons, lambda r: r IS NULL OR
               NOT regexp_full_match(r, '[A-Z_]+:[^:]+'))) > 0
        LIMIT 1
    """).fetchone()
    if invalid:
        raise ValueError(f"Incomplete quarantine record for source row {invalid[0]}")


def build(db, files, start=date(2024, 1, 1), end=date(2025, 12, 31), expected=None):
    if start > end:
        raise ValueError("Invalid sales window")
    db.execute("BEGIN")
    try:
        for name in SOURCES:
            db.execute(f"SET VARIABLE {name} = ?", [str(files[name])])
        db.execute("SET VARIABLE window_start = ?", [start])
        db.execute("SET VARIABLE window_end = ?", [end])
        db.execute(Path(__file__).with_suffix(".sql").read_text())
        counts = {}
        for table in ("sales", "sales_rejected", "sales_duplicates"):
            counts[table] = db.execute(
                f"SELECT count(*) FROM silver.{table}"
            ).fetchone()[0]
        raw = db.execute("SELECT count(*) FROM source_lines").fetchone()[0]
        if sum(counts.values()) != raw or (expected is not None and raw != expected):
            raise ValueError("Sales counts do not reconcile")
        verify_outcomes(db)
        db.execute("COMMIT")
        return counts
    except Exception:
        db.execute("ROLLBACK")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lake", type=Path, default=Path("lake"))
    parser.add_argument("--start", type=date.fromisoformat, default=date(2024, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2025, 12, 31))
    args = parser.parse_args()
    files, expected = bronze_files(args.lake)
    folder = args.lake / "silver/sales"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with duckdb.connect(str(folder / "sales.duckdb")) as db:
        print(build(db, files, args.start, args.end, expected))
