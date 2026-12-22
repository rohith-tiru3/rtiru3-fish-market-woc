-- Run from the repository root with duckdb -bail -markdown :memory: < scripts/profile_all.sql
-- Preserve raw CSV formatting, including leading zeros and currency symbols.
CREATE OR REPLACE TEMP VIEW profile_records AS
SELECT
    'customer_reviews' AS dataset,
    to_json(r) AS doc
FROM (
    SELECT
        *,
        struct_extract(photo, 'file') AS "photo.file",
        struct_extract(photo, 'tags') AS "photo.tags",
        struct_extract(photo, 'width') AS "photo.width",
        struct_extract(photo, 'height') AS "photo.height"
    FROM read_json_auto('data/raw/customer_reviews.jsonl', format = 'newline_delimited')
) AS r
UNION ALL
SELECT
    'fish_market_sales' AS dataset,
    to_json(s) AS doc
FROM read_csv('data/raw/fish_market_sales.csv', all_varchar = true) AS s
UNION ALL
SELECT
    'fish_catalogue' AS dataset,
    to_json(f) AS doc
FROM read_json_auto('data/reference/fish_catalogue.json', format = 'array') AS f
UNION ALL
SELECT
    'price_list' AS dataset,
    to_json(p) AS doc
FROM read_json_auto('data/reference/price_list.json', format = 'array') AS p
UNION ALL
SELECT
    'stores' AS dataset,
    to_json(t) AS doc
FROM read_csv('data/reference/stores.csv', all_varchar = true) AS t
UNION ALL
SELECT
    'order_events' AS dataset,
    to_json(e) AS doc
FROM read_json_auto('data/stream/order_events.jsonl', format = 'newline_delimited') AS e;

SELECT
    dataset,
    count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM profile_records
GROUP BY dataset
ORDER BY dataset;

-- Each field contributes one row per source record, including JSON nulls.
-- Count the full photo object and each ordered tags array as individual values.
SELECT
    src.dataset,
    j.key AS column_name,
    count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM profile_records AS src, LATERAL json_each(src.doc) AS j
GROUP BY src.dataset, j.key
ORDER BY src.dataset, min(j.id);
