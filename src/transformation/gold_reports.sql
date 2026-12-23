-- Monday-based ISO weeks. Group across price versions by business ID.
CREATE OR REPLACE VIEW gold.weekly_sales AS
SELECT
    date_trunc('week', d.calendar_date)::date AS week_start,
    d.iso_year,
    d.iso_week,
    f.fish_id,
    f.name AS fish_name,
    t.store_id,
    t.store_name,
    h.channel,
    sum(s.quantity) AS net_units,
    sum(s.line_total_gbp) AS net_revenue_gbp
FROM gold.fact_sales AS s
INNER JOIN gold.dim_date AS d ON s.order_date_key = d.date_key
INNER JOIN gold.dim_fish AS f ON s.fish_key = f.fish_key
INNER JOIN gold.dim_store AS t ON s.store_key = t.store_key
INNER JOIN gold.dim_channel AS h ON s.channel_key = h.channel_key
GROUP BY ALL;

-- Include every calendar day, even if no carp was sold.
CREATE OR REPLACE VIEW gold.carp_price_cut AS
WITH daily AS (
    SELECT
        s.order_date_key,
        sum(s.quantity) AS units,
        sum(s.line_total_gbp) AS revenue_gbp
    FROM gold.fact_sales AS s
    INNER JOIN gold.dim_fish AS f ON s.fish_key = f.fish_key
    WHERE f.fish_id = 'F05'
    GROUP BY s.order_date_key
)

SELECT
    f.list_price_gbp,
    CASE WHEN d.calendar_date < date '2024-07-06' THEN 'before' ELSE 'after' END AS price_period,
    min(d.calendar_date) AS first_day,
    max(d.calendar_date) AS last_day,
    count(*) AS calendar_days,
    sum(coalesce(a.units, 0)) AS net_units,
    sum(coalesce(a.revenue_gbp, 0)) AS net_revenue_gbp,
    round(avg(coalesce(a.units, 0)), 3) AS units_per_day,
    round(avg(coalesce(a.revenue_gbp, 0)), 2) AS revenue_per_day_gbp
FROM gold.dim_date AS d
INNER JOIN gold.dim_fish AS f
    ON
        f.fish_id = 'F05'
        AND d.calendar_date BETWEEN f.valid_from AND coalesce(f.valid_to, date '9999-12-31')
LEFT JOIN daily AS a ON d.date_key = a.order_date_key
GROUP BY ALL
ORDER BY first_day;

CREATE OR REPLACE VIEW gold.top_20_customers AS
WITH spend AS (
    SELECT
        c.customer_id,
        count(DISTINCT s.order_id) AS orders,
        sum(s.line_total_gbp) AS expenditure_gbp
    FROM gold.fact_sales AS s
    INNER JOIN gold.dim_customer AS c ON s.customer_key = c.customer_key
    WHERE c.customer_id IS NOT null
    GROUP BY c.customer_id
)

SELECT
    customer_id,
    orders,
    expenditure_gbp,
    row_number() OVER (ORDER BY expenditure_gbp DESC, customer_id ASC) AS spend_rank
FROM spend
ORDER BY spend_rank
LIMIT 20;

-- The fact already references the customer version effective on the order date.
CREATE OR REPLACE VIEW gold.order_addresses AS
SELECT DISTINCT
    s.order_id,
    d.calendar_date AS order_date,
    c.customer_id,
    c.customer_key,
    c.postcode_district,
    c.valid_from,
    c.valid_to
FROM gold.fact_sales AS s
INNER JOIN gold.dim_date AS d ON s.order_date_key = d.date_key
INNER JOIN gold.dim_customer AS c ON s.customer_key = c.customer_key;
