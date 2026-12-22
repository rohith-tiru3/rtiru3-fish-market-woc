-- Run from the repository root with duckdb -bail -markdown :memory: < scripts/customer_identity.sql
-- CSV record 1 is the header. Keep contact details in temporary tables only.
CREATE TEMP TABLE contacts AS
SELECT
    ordinality + 1 AS csv_row,
    order_id,
    sha256(nullif(lower(trim(email)), '')) AS email_id,
    nullif(regexp_replace(phone, '[^0-9]', '', 'g'), '') AS phone_key,
    nullif(regexp_replace(lower(trim(customer_name)), '\s+', ' ', 'g'), '') AS name_key,
    nullif(regexp_replace(upper(postcode), '\s+', '', 'g'), '') AS postcode_key
FROM
    read_csv('data/raw/fish_market_sales.csv', normalize_names = true, all_varchar = true)
    WITH ORDINALITY;

CREATE TEMP VIEW candidates AS
WITH phones AS (
    SELECT
        phone_key,
        count(DISTINCT email_id) AS phone_matches,
        min(email_id) AS phone_id
    FROM contacts
    WHERE phone_key IS NOT null
    GROUP BY phone_key
),

locations AS (
    SELECT
        name_key,
        postcode_key,
        count(DISTINCT email_id) AS location_matches,
        min(email_id) AS location_id
    FROM contacts
    GROUP BY name_key, postcode_key
),

names AS (
    SELECT
        name_key,
        count(DISTINCT email_id) AS name_matches
    FROM contacts
    GROUP BY name_key
)

SELECT
    c.csv_row,
    c.order_id,
    c.email_id,
    c.phone_key,
    c.name_key,
    c.postcode_key,
    phones.phone_matches,
    locations.location_matches,
    names.name_matches,
    CASE WHEN phones.phone_matches = 1 THEN phones.phone_id END AS unique_phone_id,
    CASE WHEN locations.location_matches = 1 THEN locations.location_id END AS unique_location_id
FROM contacts AS c
LEFT JOIN phones ON c.phone_key = phones.phone_key
LEFT JOIN locations ON c.name_key = locations.name_key AND c.postcode_key = locations.postcode_key
LEFT JOIN names ON c.name_key = names.name_key;

CREATE TEMP TABLE resolved_sales AS
WITH evidence AS (
    SELECT
        *,
        coalesce(email_id, unique_phone_id) AS direct_id
    FROM candidates
),

orders AS (
    SELECT
        order_id,
        min(direct_id) AS order_customer,
        count(DISTINCT direct_id) AS identities,
        count(DISTINCT name_key) AS order_names
    FROM evidence
    GROUP BY order_id
),

decisions AS (
    SELECT
        e.*,
        o.order_customer,
        CASE
            WHEN o.identities > 1 OR e.phone_matches > 1 OR e.email_id <> e.unique_phone_id
                THEN 'conflict'
            WHEN e.email_id IS NOT null THEN 'email'
            WHEN e.unique_phone_id IS NOT null THEN 'phone'
            WHEN e.location_matches > 1 OR o.order_customer <> e.unique_location_id THEN 'conflict'
            WHEN e.unique_location_id IS NOT null THEN 'name and postcode'
            WHEN o.identities = 1 AND o.order_names = 1 AND e.name_key IS NOT null THEN 'same order'
            ELSE 'unresolved'
        END AS match_method
    FROM evidence AS e LEFT JOIN orders AS o ON e.order_id = o.order_id
)

SELECT
    csv_row,
    order_id,
    name_matches,
    match_method,
    CASE match_method
        WHEN 'email' THEN email_id
        WHEN 'phone' THEN unique_phone_id
        WHEN 'name and postcode' THEN unique_location_id
        WHEN 'same order' THEN order_customer
    END AS customer_id
FROM decisions;

SELECT
    match_method,
    count(*) AS sales_rows,
    count(DISTINCT customer_id) AS customers
FROM resolved_sales
GROUP BY match_method
ORDER BY sales_rows DESC;
SELECT
    count(DISTINCT customer_id) AS sales_customers,
    count(customer_id) AS resolved_rows,
    count(*) - count(customer_id) AS unresolved_rows
FROM resolved_sales;
SELECT
    count(DISTINCT name_key) AS shared_names,
    count(DISTINCT email_id) AS emails,
    count(*) AS affected_rows
FROM candidates
WHERE name_matches > 1;
SELECT
    countif(phone_matches > 1) AS shared_phone_rows,
    countif(location_matches > 1) AS shared_name_postcode_rows
FROM candidates;
SELECT
    csv_row,
    order_id,
    name_matches,
    match_method
FROM resolved_sales
WHERE match_method NOT IN ('email', 'phone')
ORDER BY csv_row;

CREATE TEMP VIEW review_matches AS
WITH s AS (SELECT DISTINCT customer_id FROM resolved_sales)

SELECT
    r.review_id,
    r.customer_ref,
    s.customer_id
FROM read_json_auto('data/raw/customer_reviews.jsonl') AS r
LEFT JOIN s
    ON r.customer_ref = s.customer_id;
SELECT
    count(customer_id) AS matched_reviews,
    count(*) - count(customer_id) AS unmatched_reviews,
    count(DISTINCT customer_ref) FILTER (WHERE customer_id IS null) AS review_only_ids
FROM review_matches;
SELECT count(*) AS combined_ids FROM (
    SELECT customer_id FROM resolved_sales
    WHERE customer_id IS NOT null
    UNION
    SELECT customer_ref FROM review_matches
    WHERE customer_ref IS NOT null
);
SELECT review_id FROM review_matches
WHERE customer_id IS null
ORDER BY review_id;
