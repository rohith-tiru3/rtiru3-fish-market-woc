-- Run on a fresh schema. Both result columns should equal 1.
USE fish_market_gold;
START TRANSACTION;
INSERT INTO dim_date VALUES
(20240705, '2024-07-05', 'Friday', 27, 7, 3, 2024),
(20240706, '2024-07-06', 'Saturday', 27, 7, 3, 2024);
INSERT INTO dim_customer (customer_key, customer_id, delivery_address, valid_from, valid_to, is_current)
VALUES (-1, 'test', 'Old', '2024-01-01', '2024-07-05', FALSE),
(-2, 'test', 'New', '2024-07-06', NULL, TRUE);
INSERT INTO dim_fish VALUES
(-1, 'carp', 'Carp', 'Freshwater', 35, '2024-01-01', '2024-07-05', FALSE),
(-2, 'carp', 'Carp', 'Freshwater', 15, '2024-07-06', NULL, TRUE);
INSERT INTO dim_store VALUES (-1, 'test', 'Test store', NULL);
INSERT INTO dim_channel VALUES (-1, 'Phone');
INSERT INTO fact_sales VALUES
('a', 20240705, -1, -1, -1, -1, 10, 35, 10, 315, FALSE),
('b', 20240706, -2, -2, -1, -1, -1, 15, 0, -15, TRUE);
INSERT INTO fact_reviews VALUES ('r', 20240706, -2, -2, 5, 0, FALSE, NULL);

SELECT COUNT(*) = 2 AND SUM(s.line_total_gbp) = 300 AS sales_ok
FROM fact_sales AS s
INNER JOIN dim_date AS d ON s.order_date_key = d.date_key
INNER JOIN dim_customer AS c ON s.customer_key = c.customer_key
INNER JOIN dim_fish AS f ON s.fish_key = f.fish_key
INNER JOIN dim_store AS st ON s.store_key = st.store_key
INNER JOIN dim_channel AS ch ON s.channel_key = ch.channel_key
WHERE
    d.`date` BETWEEN c.valid_from AND COALESCE(c.valid_to, '9999-12-31')
    AND d.`date` BETWEEN f.valid_from AND COALESCE(f.valid_to, '9999-12-31')
    AND s.unit_price_gbp = f.list_price_gbp;

SELECT COUNT(*) = 1 AS reviews_ok
FROM fact_reviews AS r
INNER JOIN dim_date AS d ON r.posted_date_key = d.date_key
INNER JOIN dim_customer AS c ON r.customer_key = c.customer_key
INNER JOIN dim_fish AS f ON r.fish_key = f.fish_key
WHERE d.`date` = '2024-07-06' AND c.delivery_address = 'New' AND f.list_price_gbp = 15;
ROLLBACK;
