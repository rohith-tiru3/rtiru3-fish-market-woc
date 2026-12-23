-- DuckDB. Run from the repository root with:
-- duckdb -bail fish_market.duckdb < src/infra/operational_3nf.sql
BEGIN TRANSACTION;
CREATE SCHEMA IF NOT EXISTS operational;

CREATE SEQUENCE IF NOT EXISTS operational.customer_seq START 1;
CREATE SEQUENCE IF NOT EXISTS operational.address_seq START 1;
CREATE SEQUENCE IF NOT EXISTS operational.order_seq START 1;
CREATE SEQUENCE IF NOT EXISTS operational.line_seq START 1;

CREATE TABLE IF NOT EXISTS operational.customer (
    customer_id BIGINT PRIMARY KEY DEFAULT nextval('operational.customer_seq'),
    customer_ref VARCHAR UNIQUE,
    customer_name VARCHAR NOT NULL,
    email VARCHAR,
    phone VARCHAR
);

CREATE TABLE IF NOT EXISTS operational.delivery_address (
    address_id BIGINT PRIMARY KEY DEFAULT nextval('operational.address_seq'),
    address_line VARCHAR NOT NULL,
    postcode VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS operational.store (
    store_id VARCHAR PRIMARY KEY,
    store_name VARCHAR NOT NULL,
    area VARCHAR NOT NULL,
    postcode_district VARCHAR NOT NULL,
    opened_on DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS operational.sales_channel (
    channel_code VARCHAR PRIMARY KEY,
    channel_name VARCHAR NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS operational.payment_method (
    method_code VARCHAR PRIMARY KEY,
    method_name VARCHAR NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS operational.fish (
    fish_id VARCHAR PRIMARY KEY,
    name VARCHAR NOT NULL UNIQUE,
    category VARCHAR NOT NULL,
    origin VARCHAR NOT NULL,
    unit VARCHAR NOT NULL,
    msc_certified BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS operational.list_price (
    fish_id VARCHAR REFERENCES operational.fish (fish_id),
    valid_from DATE,
    valid_to DATE,
    price_gbp DECIMAL(12, 2) NOT NULL CHECK (price_gbp > 0),
    PRIMARY KEY (fish_id, valid_from),
    CHECK (valid_to IS NULL OR valid_to >= valid_from)
);

CREATE TABLE IF NOT EXISTS operational.sales_order (
    order_id BIGINT PRIMARY KEY DEFAULT nextval('operational.order_seq'),
    source_system VARCHAR NOT NULL,
    source_order_id VARCHAR NOT NULL,
    order_date DATE,
    order_time TIME,
    customer_id BIGINT REFERENCES operational.customer (customer_id),
    address_id BIGINT REFERENCES operational.delivery_address (address_id),
    store_id VARCHAR NOT NULL REFERENCES operational.store (store_id),
    channel_code VARCHAR NOT NULL REFERENCES operational.sales_channel (channel_code),
    method_code VARCHAR REFERENCES operational.payment_method (method_code),
    UNIQUE (source_system, source_order_id)
);

CREATE TABLE IF NOT EXISTS operational.order_line (
    line_id BIGINT PRIMARY KEY DEFAULT nextval('operational.line_seq'),
    order_id BIGINT NOT NULL REFERENCES operational.sales_order (order_id),
    line_number INTEGER NOT NULL CHECK (line_number > 0),
    fish_id VARCHAR NOT NULL REFERENCES operational.fish (fish_id),
    quantity INTEGER NOT NULL CHECK (quantity <> 0),
    unit_price_gbp DECIMAL(12, 2) NOT NULL CHECK (unit_price_gbp > 0),
    -- Supply 0 for a blank spreadsheet discount and NULL for an unknown stream discount.
    discount_pct DECIMAL(5, 2) CHECK (discount_pct BETWEEN 0 AND 100),
    notes VARCHAR,
    UNIQUE (order_id, line_number)
);

CREATE TABLE IF NOT EXISTS operational.order_event (
    event_id VARCHAR PRIMARY KEY,
    line_id BIGINT NOT NULL REFERENCES operational.order_line (line_id),
    event_time TIMESTAMP NOT NULL,
    event_type VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS operational.review (
    review_id VARCHAR PRIMARY KEY,
    customer_id BIGINT NOT NULL REFERENCES operational.customer (customer_id),
    fish_id VARCHAR REFERENCES operational.fish (fish_id),
    posted_at TIMESTAMP NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    title VARCHAR NOT NULL,
    review_text VARCHAR NOT NULL,
    likes INTEGER NOT NULL DEFAULT 0 CHECK (likes >= 0)
);

CREATE TABLE IF NOT EXISTS operational.review_photo (
    review_id VARCHAR PRIMARY KEY REFERENCES operational.review (review_id),
    file_path VARCHAR NOT NULL,
    width INTEGER NOT NULL CHECK (width > 0),
    height INTEGER NOT NULL CHECK (height > 0)
);

CREATE TABLE IF NOT EXISTS operational.photo_tag (
    review_id VARCHAR REFERENCES operational.review_photo (review_id),
    tag_position INTEGER CHECK (tag_position > 0),
    tag VARCHAR NOT NULL,
    PRIMARY KEY (review_id, tag_position)
);

CREATE OR REPLACE VIEW operational.line_totals AS
SELECT
    line_id,
    order_id,
    quantity < 0 AS is_refund,
    round(quantity * unit_price_gbp * (1 - discount_pct * 0.01), 2) AS line_total_gbp
FROM operational.order_line;

-- Check this view before committing a load. Inclusive periods overlap if
-- the next start is on or before the previous end, including an open end.
CREATE OR REPLACE VIEW operational.integrity_issues AS
WITH periods AS (
    SELECT
        fish_id,
        valid_from,
        valid_to,
        lead(valid_from) OVER (PARTITION BY fish_id ORDER BY valid_from) AS next_start
    FROM operational.list_price
)

SELECT
    'overlapping_prices' AS issue,
    fish_id AS record_id,
    valid_from
FROM periods
WHERE next_start IS NOT NULL AND (valid_to IS NULL OR next_start <= valid_to)
UNION ALL
SELECT
    'order_without_lines' AS issue,
    cast(o.order_id AS VARCHAR) AS record_id,
    cast(NULL AS DATE) AS valid_from
FROM operational.sales_order AS o
WHERE NOT EXISTS (
    SELECT 1 FROM operational.order_line AS l
    WHERE l.order_id = o.order_id
);

COMMIT;
