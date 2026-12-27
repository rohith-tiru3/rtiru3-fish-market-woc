CREATE SCHEMA IF NOT EXISTS gold;

CREATE OR REPLACE TEMP TABLE reviews AS
SELECT
    r.review_id,
    try_cast(r.posted_at AS timestamp) AS posted_at,
    r.customer_ref AS customer_id,
    coalesce(lower(a.canonical_name), lower(trim(r.fish))) AS fish_name,
    r.rating,
    r.likes,
    r.photo IS NOT null AS has_photo
FROM review_input AS r
LEFT JOIN aliases_input AS a ON lower(trim(r.fish)) = a.input_name;

CREATE OR REPLACE TEMP TABLE activity AS
SELECT
    customer_id,
    ordered_at::date AS event_date
FROM sales_input
UNION ALL
SELECT
    customer_id,
    posted_at::date AS event_date
FROM reviews;

CREATE OR REPLACE TABLE gold.dim_date AS
WITH bounds AS (
    SELECT
        min(event_date) AS first_day,
        max(event_date) AS last_day
    FROM activity
)

SELECT
    strftime(d, '%Y%m%d')::integer AS date_key,
    d::date AS calendar_date,
    dayname(d) AS day_name,
    week(d) AS iso_week,
    isoyear(d) AS iso_year,
    month(d) AS month, -- noqa: RF04
    quarter(d) AS quarter, -- noqa: RF04
    year(d) AS year -- noqa: RF04
FROM bounds, generate_series(first_day, last_day, INTERVAL 1 DAY) AS dates (d);

CREATE OR REPLACE TABLE gold.dim_store AS
SELECT
    row_number() OVER (ORDER BY store_id) AS store_key,
    store_id,
    store_name,
    area,
    postcode_district,
    opened_on::date AS opened_on
FROM read_csv(getvariable('stores'), hive_partitioning = false);

CREATE OR REPLACE TABLE gold.dim_channel (
    channel_key integer PRIMARY KEY,
    channel varchar UNIQUE NOT NULL
);
INSERT INTO gold.dim_channel VALUES (1, 'walk_in'), (2, 'online'), (3, 'phone');

CREATE OR REPLACE TABLE gold.dim_fish AS
SELECT
    row_number() OVER (ORDER BY p.fish_id, p.valid_from) AS fish_key,
    p.fish_id,
    f.name,
    f.category,
    f.origin,
    f.unit,
    f.msc_certified,
    p.price_gbp::decimal(12, 2) AS list_price_gbp,
    p.valid_from::date AS valid_from,
    p.valid_to::date AS valid_to,
    p.valid_to IS null AS is_current
FROM read_json_auto(getvariable('price_list'), hive_partitioning = false) AS p
LEFT JOIN read_json_auto(getvariable('fish_catalogue'), hive_partitioning = false) AS f
    ON p.fish_id = f.fish_id
UNION ALL
SELECT
    0 AS fish_key,
    null AS fish_id,
    'Unspecified' AS name, -- noqa: RF04
    null AS category,
    null AS origin,
    null AS unit,
    null AS msc_certified,
    null AS list_price_gbp,
    min(calendar_date) AS valid_from,
    null AS valid_to,
    true AS is_current
FROM gold.dim_date;

-- A missing address is not a move. Compare full addresses only inside temporary storage.
CREATE OR REPLACE TEMP TABLE addresses AS
SELECT DISTINCT
    customer_id,
    ordered_at::date AS observed_on,
    lower(delivery_address) AS street,
    postcode
FROM sales_input
WHERE customer_id IS NOT null AND delivery_address IS NOT null;

SELECT error('Conflicting addresses on the same day')
FROM addresses
GROUP BY customer_id, observed_on
HAVING count(*) > 1;

CREATE OR REPLACE TABLE gold.dim_customer AS
WITH first_seen AS (
    SELECT
        customer_id,
        min(event_date) AS observed_on
    FROM activity
    WHERE customer_id IS NOT null
    GROUP BY customer_id
),

observations AS (
    SELECT
        customer_id,
        observed_on,
        street,
        postcode
    FROM addresses
    UNION ALL
    SELECT
        f.customer_id,
        f.observed_on,
        null AS street,
        null AS postcode
    FROM first_seen AS f
    ANTI JOIN addresses AS a ON f.customer_id = a.customer_id AND f.observed_on = a.observed_on
),

changes AS (
    SELECT
        customer_id,
        observed_on,
        postcode
    FROM observations
    WINDOW w AS (PARTITION BY customer_id ORDER BY observed_on)
    QUALIFY
        row_number() OVER w = 1 OR street IS DISTINCT FROM lag(street) OVER w
        OR postcode IS DISTINCT FROM lag(postcode) OVER w
),

periods AS (
    SELECT
        customer_id,
        left(postcode, length(postcode) - 3) AS postcode_district,
        observed_on AS valid_from,
        lead(observed_on) OVER (PARTITION BY customer_id ORDER BY observed_on) - 1 AS valid_to
    FROM changes
)

SELECT
    row_number() OVER (ORDER BY customer_id, valid_from) AS customer_key,
    customer_id,
    postcode_district,
    valid_from,
    valid_to,
    valid_to IS null AS is_current
FROM periods
UNION ALL
SELECT
    0 AS customer_key,
    null AS customer_id,
    null AS postcode_district,
    min(calendar_date) AS valid_from,
    null AS valid_to,
    true AS is_current
FROM gold.dim_date;

CREATE OR REPLACE TABLE gold.fact_sales AS
SELECT
    s.sales_line_id,
    s.order_id,
    d.date_key AS order_date_key,
    c.customer_key,
    f.fish_key,
    t.store_key,
    h.channel_key,
    s.quantity,
    s.unit_price_gbp,
    s.discount_pct,
    s.line_total_gbp,
    s.is_refund
FROM sales_input AS s
INNER JOIN gold.dim_date AS d ON s.ordered_at::date = d.calendar_date
INNER JOIN gold.dim_store AS t ON s.store_id = t.store_id
INNER JOIN gold.dim_channel AS h ON s.sales_channel = h.channel
INNER JOIN gold.dim_customer AS c
    ON
        s.customer_id IS NOT DISTINCT FROM c.customer_id
        AND d.calendar_date BETWEEN c.valid_from AND coalesce(c.valid_to, date '9999-12-31')
INNER JOIN gold.dim_fish AS f
    ON
        s.fish_id = f.fish_id
        AND d.calendar_date BETWEEN f.valid_from AND coalesce(f.valid_to, date '9999-12-31');

CREATE OR REPLACE TABLE gold.fact_reviews AS
SELECT
    r.review_id,
    d.date_key AS posted_date_key,
    c.customer_key,
    f.fish_key,
    r.rating,
    r.likes,
    r.has_photo,
    null::decimal(5, 4) AS sentiment_score
FROM reviews AS r
INNER JOIN gold.dim_date AS d ON r.posted_at::date = d.calendar_date
INNER JOIN gold.dim_customer AS c
    ON
        r.customer_id IS NOT DISTINCT FROM c.customer_id
        AND d.calendar_date BETWEEN c.valid_from AND coalesce(c.valid_to, date '9999-12-31')
INNER JOIN gold.dim_fish AS f
    ON
        ((r.fish_name IS null AND f.fish_key = 0) OR (r.fish_name = lower(f.name) AND f.fish_key <> 0))
        AND d.calendar_date BETWEEN f.valid_from AND coalesce(f.valid_to, date '9999-12-31');

ALTER TABLE gold.dim_date ADD PRIMARY KEY (date_key);
ALTER TABLE gold.dim_customer ADD PRIMARY KEY (customer_key);
ALTER TABLE gold.dim_fish ADD PRIMARY KEY (fish_key);
ALTER TABLE gold.dim_store ADD PRIMARY KEY (store_key);
ALTER TABLE gold.fact_sales ADD PRIMARY KEY (sales_line_id);
ALTER TABLE gold.fact_reviews ADD PRIMARY KEY (review_id);

SELECT CASE
    WHEN
        (SELECT count(*) FROM sales_input) <> (SELECT count(*) FROM gold.fact_sales)
        OR (SELECT count(*) FROM reviews) <> (SELECT count(*) FROM gold.fact_reviews)
        THEN error('Missing dimension match for sale or review')
END AS validation_error;

SELECT error('Invalid or overlapping fish price period') AS validation_error
FROM (
    SELECT
        fish_id,
        name,
        list_price_gbp,
        valid_from,
        valid_to,
        lead(valid_from) OVER (PARTITION BY fish_id ORDER BY valid_from) AS next_start
    FROM gold.dim_fish
    WHERE fish_key <> 0
) AS history
WHERE
    fish_id IS null OR name IS null OR list_price_gbp IS null OR list_price_gbp <= 0
    OR valid_from IS null OR valid_from > valid_to
    OR coalesce(valid_to, date '9999-12-31') >= next_start;

SELECT error('Invalid rating or likes') AS validation_error
FROM gold.fact_reviews
WHERE rating IS null OR rating NOT BETWEEN 1 AND 5 OR likes IS null OR likes < 0;
