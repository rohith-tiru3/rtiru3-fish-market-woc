"""Ensure the gold checks detect bad data even without database constraints."""

import unittest

import duckdb

from src.quality.gold import validate_gold


class GoldQualityTests(unittest.TestCase):
    def setUp(self):
        self.db = duckdb.connect()
        self.addCleanup(self.db.close)
        self.db.execute("""
            CREATE SCHEMA gold;
            CREATE TABLE gold.dim_date AS SELECT 20240706 AS date_key;
            CREATE TABLE gold.dim_customer AS SELECT 0 AS customer_key;
            CREATE TABLE gold.dim_fish AS SELECT 1 AS fish_key;
            CREATE TABLE gold.dim_store AS SELECT 2 AS store_key;
            CREATE TABLE gold.dim_channel AS SELECT 3 AS channel_key, 'walk_in' AS channel;
            CREATE TABLE gold.fact_sales AS
            SELECT 'sale' AS sales_line_id, 20240706 AS order_date_key, 0 AS customer_key,
                   1 AS fish_key, 2 AS store_key, 3 AS channel_key,
                   -1 AS quantity, 1.05 AS unit_price_gbp, 10.00 AS discount_pct,
                   -0.95 AS line_total_gbp;
            CREATE TABLE gold.fact_reviews AS
            SELECT 'review' AS review_id, 20240706 AS posted_date_key,
                   0 AS customer_key, 1 AS fish_key;
        """)

    def test_discounted_refund_rounds_half_away_from_zero(self):
        validate_gold(self.db)

    def test_duplicate_and_null_keys(self):
        self.db.execute("""
            INSERT INTO gold.dim_store VALUES (2), (NULL);
            INSERT INTO gold.fact_reviews SELECT * FROM gold.fact_reviews;
        """)
        with self.assertRaises(ValueError) as error:
            validate_gold(self.db)
        self.assertIn("dim_store.store_key: 1 null, 1 duplicate", str(error.exception))
        self.assertIn(
            "fact_reviews.review_id: 0 null, 1 duplicate", str(error.exception)
        )

    def test_invalid_channels(self):
        self.db.execute("INSERT INTO gold.dim_channel VALUES (4, 'web'), (5, NULL)")
        with self.assertRaisesRegex(ValueError, "dim_channel.channel: 2 invalid"):
            validate_gold(self.db)

    def test_null_and_orphaned_foreign_keys(self):
        self.db.execute("""
            UPDATE gold.fact_sales SET order_date_key = NULL, customer_key = 99,
                fish_key = NULL, store_key = 99, channel_key = NULL;
            UPDATE gold.fact_reviews SET posted_date_key = 99, customer_key = NULL, fish_key = 99;
        """)
        with self.assertRaises(ValueError) as error:
            validate_gold(self.db)
        for fact, columns in [
            (
                "fact_sales",
                [
                    "order_date_key",
                    "customer_key",
                    "fish_key",
                    "store_key",
                    "channel_key",
                ],
            ),
            ("fact_reviews", ["posted_date_key", "customer_key", "fish_key"]),
        ]:
            for column in columns:
                self.assertIn(
                    f"{fact}.{column}: 1 null or unmatched", str(error.exception)
                )

    def test_one_penny_difference_and_missing_total(self):
        for amount in ("-0.94", "NULL"):
            with self.subTest(amount=amount):
                self.db.execute(f"UPDATE gold.fact_sales SET line_total_gbp = {amount}")
                with self.assertRaisesRegex(
                    ValueError, "line_total_gbp: 1 unreconciled"
                ):
                    validate_gold(self.db)
