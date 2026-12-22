"""Validation for the silver price bootstrap."""

import json
import sys
import unittest
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.transformation.silver_prices import create_sql, parse_prices


PRICE_LIST = Path(__file__).resolve().parents[1] / "data/reference/price_list.json"


class PriceTests(unittest.TestCase):
    def test_report_refresh(self):
        from tempfile import TemporaryDirectory
        from src.transformation.silver_prices import (
            REPORT_START,
            REPORT_END,
            update_report,
        )

        with TemporaryDirectory() as folder:
            path = Path(folder) / "report.md"
            path.write_text(f"# Prices\n{REPORT_START}\nold\n{REPORT_END}\n## SQL\n")
            update_report(
                path,
                {
                    "status": "UPDATED",
                    "rows": 19,
                    "previous_row": ["F07", "Salmon", "13.50", "2025-06-01", None],
                    "current_row": ["F07", "Salmon", "14.00", "2025-06-01", None],
                    "snapshots": [["today", "123", None, "append"]],
                },
            )
            self.assertIn("£13.50 → £14.00", path.read_text())
            self.assertIn("`123`", path.read_text())
            update_report(
                path, {"status": "COLUMN_VERIFIED", "rows": 19, "null_promotions": 18}
            )
            text = path.read_text()
            self.assertEqual(text.count("## Latest run"), 1)
            self.assertIn("NULL promotions | `18`", text)
            self.assertNotIn("UPDATED", text)
            self.assertTrue(text.endswith("## SQL\n"))
            with self.assertRaises(ValueError):
                update_report(path, {"status": "FAILED", "rows": 0})
            self.assertEqual(path.read_text(), text)

    def test_promotion_migration(self):
        from unittest.mock import patch
        from src.transformation import silver_prices as prices

        with (
            patch.object(prices, "results", return_value=[("19", "0")]) as counts,
            patch.object(prices, "query") as execute,
        ):
            result = prices.add_promotion(None, "lake", [], 19)
            self.assertEqual(result["null_promotions"], 19)
            counts.return_value = [("19", "1")]
            columns = [{"Name": "is_promotion", "Type": "boolean"}]
            result = prices.add_promotion(None, "lake", columns, 19)
            self.assertEqual(result["null_promotions"], 18)
            with self.assertRaises(ValueError):
                prices.add_promotion(None, "lake", columns, 20)
            execute.assert_called_once_with(
                None,
                "lake",
                "ALTER TABLE silver.prices ADD COLUMNS (is_promotion BOOLEAN)",
            )

    def test_source(self):
        rows = parse_prices(PRICE_LIST.read_bytes())
        self.assertEqual(len(rows), 19)
        self.assertEqual(len({r[0] for r in rows}), 10)
        self.assertEqual(sum(r[-1] is None for r in rows), 10)
        self.assertIn(("F05", "Carp", "35.00", "2024-01-01", "2024-07-05"), rows)
        self.assertIn(("F05", "Carp", "15.00", "2024-07-06", None), rows)
        self.assertIn(
            "table_type='ICEBERG'", create_sql("s3://example/silver/prices/", rows)
        )

    def test_invalid_periods_and_prices(self):
        row = {
            "fish_id": "F01",
            "fish": "Tuna",
            "price_gbp": 1,
            "valid_from": "2025-01-01",
            "valid_to": None,
        }
        for batch in (
            [],
            [row, row],
            [dict(row, valid_to="2024-12-31")],
            [dict(row, price_gbp=-1)],
            [dict(row, price_gbp=1.001)],
            [row, dict(row, valid_from="2025-02-01")],
        ):
            with self.subTest(batch=batch), self.assertRaises(ValueError):
                parse_prices(json.dumps(batch))

    def test_guarded_price_update(self):
        from unittest.mock import patch
        from src.transformation import silver_prices as prices

        rows = parse_prices(PRICE_LIST.read_bytes())
        changed = prices.updated_rows(rows)
        self.assertEqual(sum(a != b for a, b in zip(rows, changed)), 1)
        self.assertIn(prices.NEW_PRICE, changed)
        history = [("t1", "123", None, "append")]
        with (
            patch.object(prices, "results", return_value=history),
            patch.object(prices, "query") as execute,
        ):
            for snapshot, data in [("999", rows), ("123", changed)]:
                with self.assertRaises(ValueError):
                    prices.price_update(None, "bucket", snapshot, rows, data)
            execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
