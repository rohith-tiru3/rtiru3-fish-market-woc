-- Run from the repository root with duckdb -bail :memory: < scripts/profile.sql
CREATE TEMP TABLE sales AS
SELECT
    "Order ID",
    "Order Date",
    "Customer Name",
    email,
    phone,
    "Delivery Address",
    postcode,
    fish,
    quantity,
    "Unit Price",
    discount,
    "Line Total",
    "Sales Channel",
    store,
    "Payment Method",
    notes
FROM read_csv('data/raw/fish_market_sales.csv', all_varchar = true);

CREATE TEMP TABLE stores AS
SELECT
    store_id,
    store_name,
    area,
    postcode_district,
    opened_on
FROM read_csv('data/reference/stores.csv', all_varchar = true);

CREATE TEMP TABLE reviews AS
SELECT
    review_id,
    posted_at,
    customer_name,
    customer_ref,
    fish,
    rating,
    title,
    text,
    likes,
    photo,
    struct_extract(photo, 'file') AS "photo.file",
    struct_extract(photo, 'tags') AS "photo.tags",
    struct_extract(photo, 'width') AS "photo.width",
    struct_extract(photo, 'height') AS "photo.height"
FROM read_json_auto('data/raw/customer_reviews.jsonl', format = 'newline_delimited');

CREATE TEMP TABLE events AS
SELECT
    event_id,
    event_time,
    event_type,
    order_id,
    channel,
    store_id,
    fish_id,
    quantity,
    unit_price_gbp
FROM read_json_auto('data/stream/order_events.jsonl', format = 'newline_delimited');

CREATE TEMP VIEW records AS
SELECT
    'fish_market_sales' AS dataset,
    to_json(sales) AS doc
FROM sales
UNION ALL
SELECT
    'customer_reviews' AS dataset,
    to_json(reviews) AS doc
FROM reviews
UNION ALL
SELECT
    'stores' AS dataset,
    to_json(stores) AS doc
FROM stores
UNION ALL
SELECT
    'order_events' AS dataset,
    to_json(events) AS doc
FROM events;

SELECT
    dataset,
    count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM records
GROUP BY dataset
ORDER BY dataset;

-- Expand one level only. Keep nested arrays and objects as single values.
SELECT
    src.dataset,
    j.key AS column_name,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM records AS src, LATERAL json_each(src.doc) AS j
GROUP BY src.dataset, j.key
ORDER BY src.dataset, min(j.id);

CREATE TEMP TABLE catalogue AS SELECT
    fish_id,
    name
FROM read_json_auto('data/reference/fish_catalogue.json');
CREATE TEMP TABLE prices AS
SELECT
    fish_id,
    price_gbp,
    valid_from,
    valid_to
FROM read_json_auto('data/reference/price_list.json');

CREATE TEMP MACRO fish_name(f) AS
CASE lower(trim(f))
    WHEN 'samon' THEN 'salmon' WHEN 'makerel' THEN 'mackerel'
    WHEN 'seabass' THEN 'sea bass' WHEN 'tuna fish' THEN 'tuna'
    WHEN 'sardine' THEN 'sardines' WHEN 'hadock' THEN 'haddock'
    ELSE lower(trim(f))
END;

CREATE TEMP VIEW lines AS
SELECT
    "Order ID",
    "Order Date",
    "Customer Name",
    email,
    phone,
    "Delivery Address",
    postcode,
    fish,
    quantity,
    "Unit Price",
    discount,
    "Line Total",
    "Sales Channel",
    store,
    "Payment Method",
    notes,
    try_strptime("Order Date", ['%Y-%m-%d %H:%M', '%d/%m/%Y', '%d %b %Y'])::date AS sold,
    replace("Unit Price", '£', '')::decimal(12, 2) AS charged,
    "Line Total"::decimal(14, 2) AS actual,
    row_number() OVER (PARTITION BY to_json(sales)) AS copy_no,
    round(quantity::integer * charged * CASE
        WHEN discount IS null THEN 1.0
        ELSE 1.0 - replace(discount, '%', '')::decimal(5, 2) * 0.01
    END, 2) AS expected
FROM sales;

SELECT
    countif(copy_no > 1) AS duplicate_rows,
    countif(copy_no = 1 AND actual <> expected) AS wrong_totals,
    countif(copy_no = 1 AND actual = 10 * expected) AS tenfold_totals,
    sum(actual) FILTER (WHERE copy_no > 1) AS duplicate_gbp,
    sum(actual - expected) FILTER (WHERE copy_no = 1) AS errors_gbp,
    sum(actual) - sum(expected) FILTER (WHERE copy_no = 1) AS overstatement_gbp
FROM lines;

SELECT
    "Order ID",
    "Order Date"
FROM lines
WHERE sold IS null OR year(sold) NOT IN (2024, 2025)
ORDER BY "Order ID";

SELECT
    countif(contains("Order Date", ':')) AS with_time,
    countif(contains("Order Date", '/')) AS slash_dates,
    countif(contains("Order Date", '/') AND day(sold) <= 12 AND day(sold) <> month(sold)) AS ambiguous,
    countif(contains("Order Date", ' ') AND NOT contains("Order Date", ':')) AS month_text,
    countif(quantity::int < 0) AS negative_qty,
    countif((quantity::int < 0) IS DISTINCT FROM coalesce(notes = 'Refund', false)) AS refund_conflicts,
    countif("Unit Price" LIKE '£%') AS pound_prefix,
    countif("Sales Channel" NOT IN ('Phone', 'Online', 'Walk-in')) AS channel_variants,
    countif(email IS null AND phone IS null) AS no_contact,
    countif(phone NOT LIKE '% %') AS compact_phones,
    countif(postcode <> upper(postcode) OR postcode NOT LIKE '% %') AS postcode_variants
FROM lines;

SELECT
    "Sales Channel",
    count(*) AS n,
    count("Delivery Address") AS addresses,
    count(postcode) AS postcodes
FROM sales
GROUP BY "Sales Channel"
ORDER BY "Sales Channel";

SELECT
    c.name,
    countif(l.fish <> c.name) AS variants,
    countif(lower(trim(l.fish)) <> lower(c.name)) AS aliases
FROM lines AS l LEFT JOIN catalogue AS c ON fish_name(l.fish) = lower(c.name)
GROUP BY c.name
ORDER BY c.name;

SELECT
    c.name,
    l.charged,
    p.price_gbp,
    count(*) AS mismatches
FROM lines AS l LEFT JOIN catalogue AS c ON fish_name(l.fish) = lower(c.name)
LEFT JOIN prices AS p
    ON
        c.fish_id = p.fish_id
        AND l.sold BETWEEN p.valid_from AND coalesce(p.valid_to, date '9999-12-31')
WHERE
    year(l.sold) IN (2024, 2025)
    AND l.charged IS DISTINCT FROM p.price_gbp::decimal(12, 2)
GROUP BY ALL
ORDER BY c.name, l.charged;

SELECT count(*) AS ambiguous_names FROM (
    SELECT lower(trim("Customer Name")) AS normal_name FROM sales
    GROUP BY normal_name
    HAVING count(DISTINCT email) > 1
);
SELECT
    address_count,
    count(*) AS customers
FROM (
    SELECT
        email,
        count(DISTINCT "Delivery Address") AS address_count
    FROM sales
    WHERE email IS NOT null
    GROUP BY email
)
GROUP BY address_count
ORDER BY address_count;

SELECT
    countif(fish IS null AND photo IS NOT null) AS photos_without_fish,
    countif(text = upper(text)) AS uppercase_reviews,
    min(rating) AS min_rating,
    max(rating) AS max_rating,
    min(likes) AS min_likes,
    max(likes) AS max_likes,
    min(posted_at) AS min_posted_at,
    max(posted_at) AS max_posted_at
FROM reviews;
SELECT
    count(*) AS unmatched_reviews,
    count(DISTINCT reviews.customer_ref) AS unmatched_refs
FROM reviews ANTI JOIN sales ON reviews.customer_ref = sha256(lower(trim(sales.email)));
SELECT count(*) AS shared_review_names FROM (
    SELECT customer_name FROM reviews
    GROUP BY customer_name
    HAVING count(DISTINCT customer_ref) > 1
);

SELECT count(*) AS unknown_sales_stores FROM sales ANTI JOIN stores ON sales.store = stores.store_name;
SELECT count(*) AS unknown_review_fish FROM reviews ANTI JOIN catalogue ON reviews.fish = catalogue.name
WHERE reviews.fish IS NOT null;

SELECT
    min(event_time) AS min_event_time,
    max(event_time) AS max_event_time,
    min(quantity) AS min_quantity,
    max(quantity) AS max_quantity,
    count(*) - count(DISTINCT row(order_id, fish_id)) AS repeated_pairs,
    countif(order_id IN (SELECT sales."Order ID" FROM sales)) AS overlapping_lines,
    countif(store_id NOT IN (SELECT stores.store_id FROM stores)) AS unknown_stores
FROM events;
SELECT
    countif(times > 1) AS multiple_times,
    countif(routes > 1) AS inconsistent_routes
FROM (
    SELECT
        order_id,
        count(DISTINCT event_time) AS times,
        count(DISTINCT row(channel, store_id)) AS routes
    FROM events
    GROUP BY order_id
);
SELECT count(*) AS event_price_issues FROM events AS e
LEFT JOIN prices AS p
    ON
        e.fish_id = p.fish_id
        AND e.event_time::date BETWEEN p.valid_from AND coalesce(p.valid_to, date '9999-12-31')
WHERE e.unit_price_gbp IS DISTINCT FROM p.price_gbp;
