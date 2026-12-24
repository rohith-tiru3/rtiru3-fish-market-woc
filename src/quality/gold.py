"""Validate the gold stars before commit or against an existing DuckDB file."""

import argparse

import duckdb

DIMENSIONS = {
    "dim_date": "date_key",
    "dim_store": "store_key",
    "dim_channel": "channel_key",
    "dim_fish": "fish_key",
    "dim_customer": "customer_key",
}
PRIMARY_KEYS = {
    **DIMENSIONS,
    "fact_sales": "sales_line_id",
    "fact_reviews": "review_id",
}
RELATIONSHIPS = {
    "fact_sales": {
        "order_date_key": "dim_date",
        "store_key": "dim_store",
        "channel_key": "dim_channel",
        "customer_key": "dim_customer",
        "fish_key": "dim_fish",
    },
    "fact_reviews": {
        "posted_date_key": "dim_date",
        "customer_key": "dim_customer",
        "fish_key": "dim_fish",
    },
}


def gold_checks(db):
    """Yield a failure message or None for each completed check."""
    for table, key in PRIMARY_KEYS.items():
        missing, repeated = db.execute(f"""
            SELECT count(*) - count({key}), count({key}) - count(DISTINCT {key})
            FROM gold.{table}
        """).fetchone()
        if missing or repeated:
            yield f"{table}.{key}: {missing} null, {repeated} duplicate"
        else:
            yield None

    channels = db.execute("""
        SELECT count(*) FROM gold.dim_channel
        WHERE channel IS NULL OR channel NOT IN ('walk_in', 'online', 'phone')
    """).fetchone()[0]
    if channels:
        yield f"dim_channel.channel: {channels} invalid"
    else:
        yield None

    for fact, links in RELATIONSHIPS.items():
        for column, dimension in links.items():
            key = DIMENSIONS[dimension]
            unmatched = db.execute(f"""
                SELECT count(*) FROM gold.{fact} AS f
                ANTI JOIN gold.{dimension} AS d ON f.{column} = d.{key}
            """).fetchone()[0]
            if unmatched:
                yield f"{fact}.{column}: {unmatched} null or unmatched in {dimension}"
            else:
                yield None

    # Signed quantity includes refunds. Keep the calculation decimal until rounding.
    incorrect = db.execute("""
        SELECT count(*) FROM gold.fact_sales
        WHERE line_total_gbp IS NULL OR line_total_gbp IS DISTINCT FROM
            round(quantity::DECIMAL(10, 0) * unit_price_gbp * (1 - discount_pct * 0.01), 2)
    """).fetchone()[0]
    if incorrect:
        yield f"fact_sales.line_total_gbp: {incorrect} unreconciled"
    else:
        yield None


def validate_gold(db):
    failures = [message for message in gold_checks(db) if message]
    if failures:
        raise ValueError("Gold validation failed\n" + "\n".join(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", nargs="?", default="lake/gold/market.duckdb")
    with duckdb.connect(parser.parse_args().database, read_only=True) as db:
        validate_gold(db)
        print("Gold keys, channels, relationships and line totals passed.")
