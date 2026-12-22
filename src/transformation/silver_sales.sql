CREATE SCHEMA IF NOT EXISTS silver;

CREATE OR REPLACE TABLE silver.fish_aliases (
    input_name varchar PRIMARY KEY,
    canonical_name varchar NOT NULL
);

INSERT INTO silver.fish_aliases VALUES
('samon', 'Salmon'), ('makerel', 'Mackerel'), ('seabass', 'Sea Bass'),
('tuna fish', 'Tuna'), ('sardine', 'Sardines'), ('hadock', 'Haddock');

CREATE OR REPLACE TEMP MACRO clean_text(x) AS nullif(trim(regexp_replace(x, '\s+', ' ', 'g')), '');
CREATE OR REPLACE TEMP MACRO money(x) AS
CASE
    WHEN regexp_full_match(trim(x), '£?[+-]?[0-9]+([.][0-9]{1,2})?')
        THEN replace(trim(x), '£', '')
END;

-- Number records before any joins, sorting or filtering. Keep empty strings in the payload.
CREATE OR REPLACE TEMP TABLE source_lines AS
WITH numbered AS (
    SELECT
        row_number() OVER () + 1 AS source_row_number,
        csv_line AS payload
    FROM read_csv(
        getvariable('fish_market_sales'), header = true, all_varchar = true,
        hive_partitioning = false,
        force_not_null
        = [
            'Order ID',
            'Order Date',
            'Customer Name',
            'Email',
            'Phone',
            'Delivery Address',
            'Postcode',
            'Fish',
            'Quantity',
            'Unit Price',
            'Discount',
            'Line Total',
            'Sales Channel',
            'Store',
            'Payment Method',
            'Notes'
        ]
    ) AS csv_line
),

digest AS (
    SELECT sha256(content) AS source_file_id FROM read_blob(getvariable('fish_market_sales'))
)

SELECT
    sha256(digest.source_file_id || '/' || numbered.source_row_number) AS sales_line_id,
    digest.source_file_id,
    numbered.source_row_number,
    numbered.payload,
    min(numbered.source_row_number) OVER (PARTITION BY numbered.payload) AS retained_row
FROM numbered CROSS JOIN digest;

CREATE OR REPLACE TABLE silver.sales_duplicates AS
SELECT
    sales_line_id,
    source_file_id,
    source_row_number,
    retained_row,
    sha256(source_file_id || '/' || retained_row) AS retained_line_id
FROM source_lines
WHERE source_row_number <> retained_row;

CREATE OR REPLACE TEMP TABLE parsed AS
SELECT
    source_lines.sales_line_id,
    source_lines.source_file_id,
    source_lines.source_row_number,
    source_lines.payload,
    upper(trim(payload."Order ID")) AS order_id,
    try_strptime(trim(payload."Order Date"), ['%Y-%m-%d %H:%M', '%d/%m/%Y', '%d %b %Y']) AS ordered_at,
    contains(payload."Order Date", ':') AS time_known,
    lower(clean_text(payload."Customer Name")) AS customer_name,
    lower(nullif(trim(payload.email), '')) AS email,
    regexp_replace(nullif(trim(payload.phone), ''), '[()\s-]', '', 'g') AS phone,
    clean_text(payload."Delivery Address") AS delivery_address,
    nullif(regexp_replace(upper(payload.postcode), '\s+', '', 'g'), '') AS postcode,
    lower(clean_text(payload.fish)) AS fish_key,
    lower(clean_text(payload.store)) AS store_key,
    CASE
        WHEN
            lower(clean_text(payload."Sales Channel")) IN ('walk-in', 'walk in', 'walk_in', 'store')
            THEN 'walk_in'
        WHEN lower(clean_text(payload."Sales Channel")) IN ('online', 'website', 'web') THEN 'online'
        WHEN lower(clean_text(payload."Sales Channel")) IN ('phone', 'telephone', 'phone order') THEN 'phone'
    END AS sales_channel,
    lower(trim(payload."Payment Method")) AS payment_method,
    nullif(trim(payload.notes), '') AS notes,
    CASE
        WHEN regexp_full_match(trim(payload.quantity), '[+-]?[0-9]+')
            THEN try_cast(payload.quantity AS integer)
    END AS quantity,
    try_cast(money(payload."Unit Price") AS decimal(12, 2)) AS unit_price_gbp,
    CASE
        WHEN trim(payload.discount) = '' THEN 0.00
        WHEN regexp_full_match(trim(payload.discount), '[0-9]+([.][0-9]{1,2})?%')
            THEN try_cast(replace(payload.discount, '%', '') AS decimal(5, 2))
    END::decimal(5, 2) AS discount_pct,
    try_cast(money(payload."Line Total") AS decimal(16, 2)) AS reported_line_total_gbp
FROM source_lines
WHERE source_lines.source_row_number = source_lines.retained_row;

-- Complete-batch evidence. Exact copies cannot change any distinct match count.
CREATE OR REPLACE TEMP TABLE identified AS
WITH evidence AS (
    SELECT
        *,
        sha256(email) AS email_id,
        CASE WHEN phone IS NOT null THEN count(DISTINCT email) OVER (PARTITION BY phone) END AS phone_count,
        CASE WHEN phone IS NOT null THEN min(sha256(email)) OVER (PARTITION BY phone) END AS phone_id,
        CASE
            WHEN postcode IS NOT null THEN count(DISTINCT email)
                OVER (PARTITION BY customer_name, postcode)
        END AS location_count,
        CASE
            WHEN postcode IS NOT null THEN min(sha256(email))
                OVER (PARTITION BY customer_name, postcode)
        END AS location_id
    FROM parsed
),

direct AS (
    SELECT
        *,
        coalesce(email_id, CASE WHEN phone_count = 1 THEN phone_id END) AS direct_id
    FROM evidence
),

orders AS (
    SELECT
        *,
        count(DISTINCT direct_id) OVER (PARTITION BY order_id) AS identities,
        min(direct_id) OVER (PARTITION BY order_id) AS order_customer,
        count(DISTINCT customer_name) OVER (PARTITION BY order_id) AS order_names
    FROM direct
)

SELECT
    sales_line_id,
    CASE
        WHEN identities > 1 OR phone_count > 1 OR email_id <> phone_id THEN 'conflict'
        WHEN email_id IS NOT null THEN 'email'
        WHEN phone_count = 1 THEN 'phone'
        WHEN location_count > 1 OR order_customer <> location_id THEN 'conflict'
        WHEN location_count = 1 THEN 'name and postcode'
        WHEN identities = 1 AND order_names = 1 AND customer_name IS NOT null THEN 'same order'
        ELSE 'unresolved'
    END AS match_method,
    CASE match_method
        WHEN 'email' THEN email_id WHEN 'phone' THEN phone_id
        WHEN 'name and postcode' THEN location_id WHEN 'same order' THEN order_customer
    END AS customer_id
FROM orders;

CREATE OR REPLACE TEMP TABLE enriched AS
WITH catalogue AS (
    SELECT
        lower(clean_text(name)) AS fish_key,
        min(fish_id) AS fish_id,
        min(name) AS fish_name
    FROM read_json_auto(getvariable('fish_catalogue'), hive_partitioning = false)
    GROUP BY fish_key
    HAVING count(*) = 1
),

stores AS (
    SELECT
        lower(clean_text(store_name)) AS store_key,
        min(store_id) AS store_id
    FROM read_csv(getvariable('stores'), hive_partitioning = false)
    GROUP BY store_key
    HAVING count(*) = 1
),

prices AS (
    SELECT
        fish_id,
        price_gbp::decimal(12, 2) AS price,
        valid_from::date AS period_start,
        valid_to::date AS period_end
    FROM read_json_auto(getvariable('price_list'), hive_partitioning = false)
)

SELECT -- noqa: AM04
    p.*,
    i.match_method,
    i.customer_id,
    c.fish_id,
    c.fish_name,
    s.store_id,
    p.quantity < 0 AS is_refund,
    try_cast(
        round(p.quantity::decimal(10, 0) * p.unit_price_gbp * (1 - p.discount_pct * 0.01), 2)
        AS decimal(16, 2)
    ) AS line_total_gbp,
    p.reported_line_total_gbp <> line_total_gbp AS total_corrected,
    effective.list_price_gbp,
    p.unit_price_gbp <> effective.list_price_gbp AS price_mismatch
FROM parsed AS p
INNER JOIN identified AS i ON p.sales_line_id = i.sales_line_id
LEFT JOIN silver.fish_aliases AS a ON p.fish_key = a.input_name
LEFT JOIN catalogue AS c ON coalesce(lower(a.canonical_name), p.fish_key) = c.fish_key
LEFT JOIN stores AS s ON p.store_key = s.store_key
LEFT JOIN LATERAL (
    SELECT CASE WHEN count(*) = 1 THEN min(prices.price) END AS list_price_gbp
    FROM prices
    WHERE
        prices.fish_id = c.fish_id AND prices.period_start <= p.ordered_at::date
        AND (prices.period_end IS null OR prices.period_end >= p.ordered_at::date)
) AS effective ON true;

CREATE OR REPLACE TEMP TABLE checked AS
SELECT -- noqa: AM04
    *,
    list_filter([
        CASE WHEN NOT regexp_full_match(order_id, 'FM-[0-9]{6}') THEN 'INVALID_ORDER_ID:Order ID' END,
        CASE
            WHEN ordered_at IS null THEN 'INVALID_DATE:Order Date'
            WHEN ordered_at::date NOT BETWEEN getvariable('window_start') AND getvariable('window_end')
                THEN 'YEAR_OUT_OF_RANGE:Order Date'
        END,
        CASE WHEN customer_name IS null THEN 'INVALID_NAME:Customer Name' END,
        CASE
            WHEN NOT regexp_full_match(email, '[^@\s]+@[^@.\s]+([.][^@.\s]+)+') THEN 'INVALID_EMAIL:Email'
        END,
        CASE WHEN NOT regexp_full_match(phone, '[0-9]{11}') THEN 'INVALID_PHONE:Phone' END,
        CASE WHEN match_method = 'conflict' THEN 'IDENTITY_CONFLICT:customer_id' END,
        CASE
            WHEN delivery_address IS null AND (sales_channel IN ('online', 'phone') OR postcode IS NOT null)
                THEN 'MISSING_ADDRESS:Delivery Address'
        END,
        CASE
            WHEN
                NOT regexp_full_match(postcode, '[A-Z0-9]{5,7}')
                OR (
                    postcode IS null
                    AND (sales_channel IN ('online', 'phone') OR delivery_address IS NOT null)
                )
                THEN 'INVALID_POSTCODE:Postcode'
        END,
        CASE WHEN fish_id IS null THEN 'UNKNOWN_FISH:Fish' END,
        CASE WHEN store_id IS null THEN 'UNKNOWN_STORE:Store' END,
        CASE WHEN sales_channel IS null THEN 'INVALID_CHANNEL:Sales Channel' END,
        CASE WHEN payment_method NOT IN ('cash', 'invoice', 'card') THEN 'INVALID_PAYMENT:Payment Method' END,
        CASE WHEN quantity IS null OR quantity = 0 THEN 'INVALID_QUANTITY:Quantity' END,
        CASE WHEN is_refund <> (lower(coalesce(notes, '')) = 'refund') THEN 'REFUND_CONFLICT:Notes' END,
        CASE WHEN unit_price_gbp IS null OR unit_price_gbp <= 0 THEN 'INVALID_PRICE:Unit Price' END,
        CASE
            WHEN discount_pct IS null OR discount_pct NOT BETWEEN 0 AND 100 THEN 'INVALID_DISCOUNT:Discount'
        END,
        CASE
            WHEN reported_line_total_gbp IS null THEN 'INVALID_TOTAL:Line Total'
            WHEN
                line_total_gbp IS null AND quantity IS NOT null AND unit_price_gbp IS NOT null
                AND discount_pct IS NOT null THEN 'TOTAL_OVERFLOW:Line Total'
            WHEN
                total_corrected AND reported_line_total_gbp <> 10 * line_total_gbp
                THEN 'TOTAL_MISMATCH:Line Total'
        END,
        CASE
            WHEN
                fish_id IS NOT null
                AND ordered_at::date BETWEEN getvariable('window_start') AND getvariable('window_end')
                AND (list_price_gbp IS null OR list_price_gbp <= 0) THEN 'PRICE_PERIOD_ERROR:price_list'
        END
    ], lambda x: x IS NOT null) AS reasons
FROM enriched;

CREATE OR REPLACE TEMP TABLE classified AS
WITH conflicts AS (
    SELECT
        order_id,
        list_filter([
            CASE WHEN count(DISTINCT ordered_at::date) > 1 THEN 'ORDER_CONFLICT:Order Date' END,
            CASE WHEN count(DISTINCT store_id) > 1 THEN 'ORDER_CONFLICT:Store' END,
            CASE WHEN count(DISTINCT sales_channel) > 1 THEN 'ORDER_CONFLICT:Sales Channel' END,
            CASE WHEN count(DISTINCT payment_method) > 1 THEN 'ORDER_CONFLICT:Payment Method' END,
            CASE WHEN count(DISTINCT customer_id) > 1 THEN 'ORDER_CONFLICT:customer_id' END
        ], lambda x: x IS NOT null) AS order_errors
    FROM checked
    WHERE len(reasons) = 0
    GROUP BY order_id
)

SELECT -- noqa: AM04
    c.*,
    CASE WHEN len(c.reasons) = 0 THEN o.order_errors ELSE c.reasons END AS violations
FROM checked AS c LEFT JOIN conflicts AS o ON c.order_id = o.order_id;

CREATE OR REPLACE TABLE silver.sales_rejected AS
SELECT
    sales_line_id,
    source_file_id,
    source_row_number,
    to_json(payload) AS raw_payload,
    current_timestamp AS rejected_at,
    violations AS reasons
FROM classified
WHERE len(violations) > 0;

CREATE OR REPLACE TABLE silver.sales AS
SELECT
    sales_line_id,
    source_file_id,
    source_row_number,
    order_id,
    ordered_at,
    time_known,
    customer_name,
    email,
    phone,
    customer_id,
    match_method,
    delivery_address,
    postcode,
    fish_id,
    fish_name,
    store_id,
    sales_channel,
    payment_method,
    notes,
    quantity,
    is_refund,
    unit_price_gbp,
    discount_pct,
    reported_line_total_gbp,
    line_total_gbp,
    total_corrected,
    list_price_gbp,
    price_mismatch
FROM classified
WHERE len(violations) = 0;

ALTER TABLE silver.sales ADD PRIMARY KEY (sales_line_id);
