"""Generate the clean training batch outside the checkout and test both layers."""

import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import duckdb

from src.quality.gold import validate_gold
from src.transformation.gold import publish
from src.transformation.silver_sales import build


class CleanPipelineTests(unittest.TestCase):
    def test_clean_batch(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            # The generator resolves its output relative to its own script path.
            script = root / "scripts/generate_data.py"
            script.parent.mkdir()
            shutil.copyfile(
                Path(__file__).resolve().parents[1] / "scripts/generate_data.py", script
            )
            subprocess.run(
                [sys.executable, str(script), "--clean"], cwd=root, check=True
            )
            data = root / "data"
            files = {p.stem: p for p in (data / "reference").iterdir()}
            files["fish_market_sales"] = data / "raw/fish_market_sales.csv"
            with files["fish_market_sales"].open(newline="") as source:
                raw = sum(1 for _ in csv.DictReader(source))
            reviews = [
                json.loads(row)
                for row in (data / "raw/customer_reviews.jsonl")
                .read_text()
                .splitlines()
            ]
            self.assertGreater(raw, 0)
            self.assertEqual(len(reviews), 1800)
            target = root / "market.duckdb"
            with duckdb.connect() as db:
                counts = build(db, files, expected=raw)
                self.assertEqual(
                    counts, {"sales": raw, "sales_duplicates": 0, "sales_rejected": 0}
                )
                self.assertEqual(
                    db.execute(
                        "SELECT count(*) FROM silver.sales WHERE total_corrected OR price_mismatch"
                    ).fetchone()[0],
                    0,
                )
                revenue = db.execute(
                    "SELECT sum(line_total_gbp) FROM silver.sales"
                ).fetchone()[0]
                gold = publish(db, reviews, target)
                self.assertEqual(gold["fact_sales"], raw)
                self.assertEqual(gold["fact_reviews"], len(reviews))
            with duckdb.connect(str(target), read_only=True) as db:
                validate_gold(db)
                self.assertEqual(
                    db.execute(
                        "SELECT sum(line_total_gbp) FROM gold.fact_sales"
                    ).fetchone()[0],
                    revenue,
                )
