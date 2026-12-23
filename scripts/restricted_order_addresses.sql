-- Run against the silver database with the gold database attached as mart.
-- Only use address evidence from the start of the matching SCD2 version.
CREATE OR REPLACE TEMP VIEW order_address_details AS
WITH observed AS (
    SELECT
        s.customer_id,
        s.ordered_at::date AS observed_on,
        s.postcode,
        min(s.delivery_address) AS delivery_address
    FROM silver.sales AS s
    INNER JOIN mart.gold.fact_sales AS g ON s.sales_line_id = g.sales_line_id
    WHERE s.customer_id IS NOT null AND s.delivery_address IS NOT null
    GROUP BY ALL
)

SELECT
    o.order_id,
    o.order_date,
    o.customer_id,
    o.customer_key,
    a.delivery_address,
    a.postcode,
    o.valid_from,
    o.valid_to
FROM mart.gold.order_addresses AS o
LEFT JOIN observed AS a
    ON
        o.customer_id = a.customer_id
        AND o.valid_from = a.observed_on
        AND o.postcode_district IS NOT null;
