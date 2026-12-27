"""End-to-end checks for the gold stars using the repository fixtures."""

import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import duckdb

from src.transformation.gold import publish
from src.transformation.silver_sales import build


class GoldTests(unittest.TestCase):
    def test_stars(self):
        files = {p.stem: p for p in Path("data/reference").iterdir()}
        files["fish_market_sales"] = Path("data/raw/fish_market_sales.csv")
        reviews = [
            json.loads(line)
            for line in Path("data/raw/customer_reviews.jsonl").read_text().splitlines()
        ]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "test.duckdb"
            with duckdb.connect() as db:
                build(db, files)
                counts = publish(db, reviews, target)
                self.assertEqual(
                    counts,
                    dict(
                        dim_date=731,
                        dim_customer=1486,
                        dim_store=3,
                        dim_channel=3,
                        dim_fish=20,
                        fact_sales=16901,
                        fact_reviews=1800,
                    ),
                )
                self.assertEqual(
                    db.execute("""
                    SELECT sum(line_total_gbp),countif(customer_key=0) FROM gold.fact_sales
                """).fetchone(),
                    (Decimal("725115.99"), 4),
                )
                self.assertEqual(
                    db.execute("""
                    SELECT countif(fish_key=0),sum(has_photo) FROM gold.fact_reviews
                """).fetchone(),
                    (146, 570),
                )
                self.assertEqual(
                    db.execute("""
                    SELECT count(*) FROM gold.fact_sales AS g
                    JOIN sales_input AS s USING (sales_line_id)
                    JOIN gold.dim_customer AS c USING (customer_key)
                    JOIN gold.dim_fish AS f USING (fish_key)
                    WHERE f.list_price_gbp IS DISTINCT FROM s.list_price_gbp
                       OR s.customer_id IS DISTINCT FROM c.customer_id
                       OR (s.postcode IS NOT NULL AND s.customer_id IS NOT NULL
                           AND c.postcode_district IS DISTINCT FROM left(s.postcode,length(s.postcode)-3))
                """).fetchone(),
                    (0,),
                )
                for fact, key in [
                    ("fact_sales", "order_date_key"),
                    ("fact_reviews", "posted_date_key"),
                ]:
                    self.assertEqual(
                        db.execute(f"""
                        SELECT count(*) FROM gold.{fact} AS g
                        JOIN gold.dim_date AS d ON g.{key}=d.date_key
                        JOIN gold.dim_fish AS f USING (fish_key)
                        JOIN gold.dim_customer AS c USING (customer_key)
                        WHERE d.calendar_date BETWEEN f.valid_from AND coalesce(f.valid_to,DATE '9999-12-31')
                          AND d.calendar_date BETWEEN c.valid_from AND coalesce(c.valid_to,DATE '9999-12-31')
                    """).fetchone(),
                        (counts[fact],),
                    )
                self.assertEqual(
                    db.execute("""
                    SELECT count(DISTINCT week_start), sum(net_units), sum(net_revenue_gbp)
                    FROM gold.weekly_sales
                """).fetchone(),
                    (105, 41980, Decimal("725115.99")),
                )
                self.assertEqual(
                    db.execute("""
                    SELECT price_period, calendar_days, net_units, net_revenue_gbp
                    FROM gold.carp_price_cut ORDER BY first_day
                """).fetchall(),
                    [
                        ("before", 187, 109, Decimal("3696.00")),
                        ("after", 544, 2202, Decimal("31753.50")),
                    ],
                )
                self.assertEqual(
                    db.execute("""
                    SELECT count(DISTINCT customer_id),sum(expenditure_gbp)
                    FROM gold.top_20_customers
                """).fetchone(),
                    (20, Decimal("94140.59")),
                )
                db.execute("USE memory")
                db.execute(Path("scripts/restricted_order_addresses.sql").read_text())
                self.assertEqual(
                    db.execute("""
                    SELECT count(*), count(DISTINCT order_id), count(delivery_address),
                           countif(order_date < valid_from OR order_date > valid_to)
                    FROM order_address_details
                """).fetchone(),
                    (9630, 9630, 8591, 0),
                )
            # Bad input must not partially replace the previously published stars.
            reviews[0]["fish"] = "Nonexistent"
            with duckdb.connect() as db:
                build(db, files)
                with self.assertRaisesRegex(duckdb.Error, "Missing dimension match"):
                    publish(db, reviews, target)
                self.assertEqual(
                    db.execute("SELECT count(*) FROM gold.fact_reviews").fetchone(),
                    (1800,),
                )
