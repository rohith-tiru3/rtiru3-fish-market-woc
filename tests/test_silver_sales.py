"""Exercise the silver sales contract with training and adversarial rows."""

import csv
import hashlib
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import duckdb

from src.transformation.silver_sales import build, verify_outcomes

DATA = Path("data")
FILES = {
    "fish_market_sales": DATA / "raw/fish_market_sales.csv",
    "fish_catalogue": DATA / "reference/fish_catalogue.json",
    "price_list": DATA / "reference/price_list.json",
    "stores": DATA / "reference/stores.csv",
}


class SalesTests(unittest.TestCase):
    def test_module_three_identity_parity(self):
        with duckdb.connect() as db:
            build(db, FILES)
            db.execute(Path("scripts/customer_identity.sql").read_text()).fetchall()
            differences = db.execute("""
                SELECT s.source_row_number
                FROM silver.sales AS s
                LEFT JOIN resolved_sales AS r ON s.source_row_number = r.csv_row
                WHERE s.customer_id IS DISTINCT FROM r.customer_id
                   OR s.match_method IS DISTINCT FROM r.match_method
                   OR (s.customer_id IS NULL) <> (s.match_method = 'unresolved')
                   OR NOT regexp_full_match(s.customer_id, '[0-9a-f]{64}')
            """).fetchall()
            self.assertEqual(differences, [])

    def test_shared_phone_conflict(self):
        with tempfile.TemporaryDirectory() as folder, duckdb.connect() as db:
            path = Path(folder) / "shared.csv"
            with FILES["fish_market_sales"].open() as source:
                row = next(csv.DictReader(source))
            with path.open("w", newline="") as dest:
                writer = csv.DictWriter(dest, fieldnames=list(row))
                writer.writeheader()
                for i, email in enumerate(["a@example.com", "b@example.com", ""], 1):
                    writer.writerow({**row, "Order ID": f"FM-{i:06}", "Email": email})
            counts = build(db, {**FILES, "fish_market_sales": path})
            self.assertEqual(counts["sales"], 0)
            self.assertEqual(
                db.execute("SELECT reasons FROM silver.sales_rejected").fetchall(),
                [(["IDENTITY_CONFLICT:customer_id"],)] * 3,
            )

    def test_quarantine_guards(self):
        with duckdb.connect() as db:
            build(db, FILES)
            db.execute("BEGIN")
            db.execute("UPDATE silver.sales_rejected SET reasons = []")
            with self.assertRaisesRegex(ValueError, "Incomplete quarantine"):
                verify_outcomes(db)
            db.execute("ROLLBACK")
            # Simulate a lost rejection and a duplicate outcome with unchanged counts.
            db.execute("""
                UPDATE silver.sales_rejected
                SET source_row_number = (SELECT min(source_row_number) FROM silver.sales_rejected),
                    sales_line_id = (SELECT arg_min(sales_line_id, source_row_number) FROM silver.sales_rejected)
            """)
            with self.assertRaisesRegex(ValueError, "Missing sales outcome"):
                verify_outcomes(db)

    def test_snapshot_and_replay(self):
        with duckdb.connect() as db:
            counts = build(db, FILES, expected=17005)
            self.assertEqual(
                counts, dict(sales=16901, sales_rejected=3, sales_duplicates=101)
            )
            self.assertEqual(
                db.execute("""
                SELECT count(DISTINCT sales_line_id), sum(total_corrected), sum(price_mismatch),
                    sum(total_corrected AND price_mismatch), sum(is_refund), sum(line_total_gbp),
                    count(DISTINCT customer_id), count(*) FILTER (WHERE customer_id IS NULL)
                FROM silver.sales
            """).fetchone(),
                (16901, 72, 106, 1, 63, Decimal("725115.99"), 899, 4),
            )
            self.assertEqual(
                db.execute("""
                SELECT count(*) FROM silver.sales
                WHERE line_total_gbp IS DISTINCT FROM round(quantity * unit_price_gbp * (1 - discount_pct * 0.01), 2)
                    OR sales_channel NOT IN ('walk_in','online','phone')
                    OR is_refund <> (quantity < 0)
                    OR price_mismatch <> (unit_price_gbp <> list_price_gbp)
                    OR (total_corrected AND reported_line_total_gbp <> 10 * line_total_gbp)
            """).fetchone(),
                (0,),
            )
            self.assertEqual(
                db.execute(
                    "SELECT DISTINCT reasons FROM silver.sales_rejected"
                ).fetchall(),
                [(["YEAR_OUT_OF_RANGE:Order Date"],)],
            )
            digest = hashlib.sha256(FILES["fish_market_sales"].read_bytes()).hexdigest()
            db.execute("""CREATE TEMP VIEW outcomes AS
                SELECT sales_line_id, source_row_number, 'accepted' AS outcome FROM silver.sales
                UNION ALL SELECT sales_line_id, source_row_number, 'rejected' FROM silver.sales_rejected
                UNION ALL SELECT sales_line_id, source_row_number, 'duplicate' FROM silver.sales_duplicates""")
            self.assertEqual(
                db.execute(
                    """SELECT count(DISTINCT source_row_number), min(source_row_number),
                max(source_row_number), count(*) FILTER (WHERE sales_line_id <> sha256(? || '/' || source_row_number))
                FROM outcomes""",
                    [digest],
                ).fetchone(),
                (17005, 2, 17006, 0),
            )
            first = db.execute(
                "SELECT * FROM outcomes ORDER BY source_row_number"
            ).fetchall()
            self.assertEqual(build(db, FILES), counts)
            self.assertEqual(
                first,
                db.execute(
                    "SELECT * FROM outcomes ORDER BY source_row_number"
                ).fetchall(),
            )

    def test_boundaries_and_quarantine(self):
        with tempfile.TemporaryDirectory() as folder, duckdb.connect() as db:
            path = Path(folder) / "sample.csv"
            with FILES["fish_market_sales"].open() as source:
                row = next(csv.DictReader(source))
            row.update(Fish="Carp", **{"Unit Price": "£15.00", "Line Total": "15.00"})
            with path.open("w", newline="") as dest:
                writer = csv.DictWriter(dest, fieldnames=list(row))
                writer.writeheader()
                for index, changes in enumerate(
                    [
                        {"Order Date": "05/07/2024"},
                        {"Order Date": "06 Jul 2024"},
                        {"Order Date": "2024-07-06 12:45", "Fish": " Samon "},
                        {"Quantity": "1.5"},
                        {"Order Date": "31/02/2024"},
                        {"Line Total": "15.01"},
                        {"Notes": "Refund"},
                        {"Sales Channel": "other"},
                        {"Fish": "unknown"},
                        {"Unit Price": "£15.001"},
                        {"Order ID": "FM-000011"},
                        {"Order ID": "FM-000011", "Payment Method": "Cash"},
                    ],
                    1,
                ):
                    writer.writerow({**row, "Order ID": f"FM-{index:06}", **changes})
            build(db, {**FILES, "fish_market_sales": path})
            self.assertEqual(
                db.execute("""SELECT fish_name,list_price_gbp,price_mismatch,time_known
                FROM silver.sales ORDER BY source_row_number""").fetchall()[:2],
                [("Carp", 35, True, False), ("Carp", 15, False, False)],
            )
            self.assertEqual(
                db.execute(
                    "SELECT fish_name FROM silver.sales WHERE time_known"
                ).fetchall(),
                [("Salmon",)],
            )
            self.assertEqual(
                [
                    r[0].split(":")[0]
                    for r in db.execute(
                        "SELECT reasons[1] FROM silver.sales_rejected ORDER BY source_row_number"
                    ).fetchall()
                ],
                [
                    "INVALID_QUANTITY",
                    "INVALID_DATE",
                    "TOTAL_MISMATCH",
                    "REFUND_CONFLICT",
                    "INVALID_CHANNEL",
                    "UNKNOWN_FISH",
                    "INVALID_PRICE",
                    "ORDER_CONFLICT",
                    "ORDER_CONFLICT",
                ],
            )
