-- DuckDB profiling walkthrough. Start DuckDB from the repository root.
-- DuckDB CLI only. The .echo commands print SQL before each result.
-- Interactive: .read scripts/profile_all_steps.sql
-- Save all results: duckdb -bail -markdown :memory: < scripts/profile_all_steps.sql > profile-results.md
-- Each section 1-6 works independently. Run A first, then B and/or C.
-- A reads the source into a temporary view. B counts rows and exact copies.
-- C counts distinct non-null values and nulls, including null percentages.
-- After all six A steps, run section 7 for the combined profile_all.sql output.
-- Only section 8 (commented out) writes files.

.echo on
-- 1A. customer_reviews
CREATE OR REPLACE TEMP VIEW prof_customer_reviews AS
SELECT to_json(r) AS doc
FROM (
    SELECT
        *,
        struct_extract(photo, 'file') AS "photo.file",
        struct_extract(photo, 'tags') AS "photo.tags",
        struct_extract(photo, 'width') AS "photo.width",
        struct_extract(photo, 'height') AS "photo.height"
    FROM read_json_auto('data/raw/customer_reviews.jsonl', format = 'newline_delimited')
) AS r;

-- 1B. Row counts for customer_reviews
SELECT
    'customer_reviews' AS dataset,
    count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_customer_reviews;

-- 1C. Column counts for customer_reviews
SELECT
    'customer_reviews' AS dataset,
    j.key AS column_name,
    count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_customer_reviews AS src, LATERAL json_each(src.doc) AS j
GROUP BY j.key
ORDER BY min(j.id);

-- 2A. fish_market_sales
CREATE OR REPLACE TEMP VIEW prof_fish_market_sales AS
SELECT to_json(s) AS doc
FROM read_csv('data/raw/fish_market_sales.csv', all_varchar = true) AS s;

-- 2B. Row counts for fish_market_sales
SELECT
    'fish_market_sales' AS dataset,
    count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_fish_market_sales;

-- 2C. Column counts for fish_market_sales
SELECT
    'fish_market_sales' AS dataset,
    j.key AS column_name,
    count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_fish_market_sales AS src, LATERAL json_each(src.doc) AS j
GROUP BY j.key
ORDER BY min(j.id);

-- 3A. fish_catalogue
CREATE OR REPLACE TEMP VIEW prof_fish_catalogue AS
SELECT to_json(f) AS doc
FROM read_json_auto('data/reference/fish_catalogue.json', format = 'array') AS f;

-- 3B. Row counts for fish_catalogue
SELECT
    'fish_catalogue' AS dataset,
    count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_fish_catalogue;

-- 3C. Column counts for fish_catalogue
SELECT
    'fish_catalogue' AS dataset,
    j.key AS column_name,
    count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_fish_catalogue AS src, LATERAL json_each(src.doc) AS j
GROUP BY j.key
ORDER BY min(j.id);

-- 4A. price_list
CREATE OR REPLACE TEMP VIEW prof_price_list AS
SELECT to_json(p) AS doc
FROM read_json_auto('data/reference/price_list.json', format = 'array') AS p;

-- 4B. Row counts for price_list
SELECT
    'price_list' AS dataset,
    count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_price_list;

-- 4C. Column counts for price_list
SELECT
    'price_list' AS dataset,
    j.key AS column_name,
    count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_price_list AS src, LATERAL json_each(src.doc) AS j
GROUP BY j.key
ORDER BY min(j.id);

-- 5A. stores
CREATE OR REPLACE TEMP VIEW prof_stores AS
SELECT to_json(t) AS doc
FROM read_csv('data/reference/stores.csv', all_varchar = true) AS t;

-- 5B. Row counts for stores
SELECT
    'stores' AS dataset,
    count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_stores;

-- 5C. Column counts for stores
SELECT
    'stores' AS dataset,
    j.key AS column_name,
    count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_stores AS src, LATERAL json_each(src.doc) AS j
GROUP BY j.key
ORDER BY min(j.id);

-- 6A. order_events
CREATE OR REPLACE TEMP VIEW prof_order_events AS
SELECT to_json(e) AS doc
FROM read_json_auto('data/stream/order_events.jsonl', format = 'newline_delimited') AS e;

-- 6B. Row counts for order_events
SELECT
    'order_events' AS dataset,
    count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_order_events;

-- 6C. Column counts for order_events
SELECT
    'order_events' AS dataset,
    j.key AS column_name,
    count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_order_events AS src, LATERAL json_each(src.doc) AS j
GROUP BY j.key
ORDER BY min(j.id);

-- 7A. Combine all six temporary views.
CREATE OR REPLACE TEMP VIEW prof_sources AS
SELECT
    'customer_reviews' AS dataset,
    doc
FROM prof_customer_reviews
UNION ALL
SELECT
    'fish_market_sales' AS dataset,
    doc
FROM prof_fish_market_sales
UNION ALL
SELECT
    'fish_catalogue' AS dataset,
    doc
FROM prof_fish_catalogue
UNION ALL
SELECT
    'price_list' AS dataset,
    doc
FROM prof_price_list
UNION ALL
SELECT
    'stores' AS dataset,
    doc
FROM prof_stores
UNION ALL
SELECT
    'order_events' AS dataset,
    doc
FROM prof_order_events;

-- 7B. Summary for all datasets
CREATE OR REPLACE TEMP VIEW prof_summary AS
SELECT
    dataset,
    count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_sources
GROUP BY dataset
ORDER BY dataset;

SELECT
    dataset,
    row_count,
    unique_rows,
    extra_copies
FROM prof_summary;

-- 7C. Column counts for all datasets
CREATE OR REPLACE TEMP VIEW prof_columns AS
SELECT
    src.dataset,
    j.key AS column_name,
    count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_sources AS src, LATERAL json_each(src.doc) AS j
GROUP BY src.dataset, j.key
ORDER BY src.dataset, min(j.id);

SELECT
    dataset,
    column_name,
    row_count,
    distinct_non_null,
    null_count,
    null_pct
FROM prof_columns;

.echo off

-- 8. Optional CSV exports after section 7. Remove the leading -- to run.
-- Choose new filenames if you want to keep previous exports.
-- COPY prof_summary TO 'profile-summary.csv' (FORMAT CSV, HEADER);
-- COPY prof_columns TO 'profile-columns.csv' (FORMAT CSV, HEADER);
