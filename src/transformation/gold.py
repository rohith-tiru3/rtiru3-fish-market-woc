"""Build the local gold stars from a clean silver replay and committed API pages."""

import argparse
import hashlib
import json
from pathlib import Path

import duckdb
import pyarrow as pa

from src.quality.gold import validate_gold
from src.transformation.silver_sales import bronze_files, build


def latest_reviews(lake):
    pages = []
    for manifest in (lake / "_metadata/manifests").rglob("manifest.json"):
        batch = json.loads(manifest.read_text())
        if batch["status"] == "SUCCESS" and batch["source_type"] == "api":
            pages.extend(e for e in batch["files"] if e["dataset"] == "reviews")
    latest = {}
    for page in sorted(pages, key=lambda p: (p["ingested_at"], p["destination"])):
        path = (lake / page["destination"]).resolve()
        if not path.is_relative_to((lake / "bronze/api/reviews").resolve()):
            raise ValueError("Unexpected review path")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != page["sha256"]:
            raise ValueError("Review page checksum mismatch")
        rows = json.loads(data)["data"]
        if len(rows) != page["record_count"]:
            raise ValueError("Review page count mismatch")
        for row in rows:
            latest[row["review_id"]] = row
    if not latest:
        raise ValueError("No committed reviews")
    return list(latest.values())


def publish(db, reviews, destination):
    # Keep identities and street addresses in the in-memory silver database.
    db.register("review_input", pa.Table.from_pylist(reviews))
    db.execute("CREATE OR REPLACE TEMP TABLE sales_input AS SELECT * FROM silver.sales")
    db.execute(
        "CREATE OR REPLACE TEMP TABLE aliases_input AS SELECT * FROM silver.fish_aliases"
    )
    target = str(destination).replace("'", "''")
    db.execute(f"ATTACH '{target}' AS mart")
    db.execute("USE mart")
    db.execute("BEGIN")
    try:
        db.execute(Path(__file__).with_suffix(".sql").read_text())
        validate_gold(db)
        db.execute(Path(__file__).with_name("gold_reports.sql").read_text())
        counts = {}
        for table in (
            "dim_date",
            "dim_store",
            "dim_channel",
            "dim_customer",
            "dim_fish",
            "fact_sales",
            "fact_reviews",
        ):
            counts[table] = db.execute(f"SELECT count(*) FROM gold.{table}").fetchone()[
                0
            ]
        db.execute("COMMIT")
        return counts
    except Exception:
        db.execute("ROLLBACK")
        raise


def main(lake):
    files, expected = bronze_files(lake)
    folder = lake / "gold"
    folder.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as db:
        build(db, files, expected=expected)
        print(publish(db, latest_reviews(lake), folder / "market.duckdb"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lake", type=Path, default=Path("lake"))
    main(parser.parse_args().lake)
