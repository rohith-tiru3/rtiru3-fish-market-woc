# DuckDB profiling commands and results

## 1A. customer_reviews

```sql
CREATE OR REPLACE TEMP VIEW prof_customer_reviews AS
SELECT to_json(r) AS doc
FROM (
    SELECT *, photo.file AS "photo.file", photo.tags AS "photo.tags",
        photo.width AS "photo.width", photo.height AS "photo.height"
    FROM read_json_auto('data/raw/customer_reviews.jsonl', format = 'newline_delimited')
) AS r;
```

## 1B. Row counts for customer_reviews

```sql
SELECT 'customer_reviews' AS dataset, count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_customer_reviews;
```

|     dataset      | row_count | unique_rows | extra_copies |
|------------------|----------:|------------:|-------------:|
| customer_reviews | 1800      | 1800        | 0            |

## 1C. Column counts for customer_reviews

```sql
SELECT 'customer_reviews' AS dataset, j.key AS column_name, count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_customer_reviews, LATERAL json_each(doc) AS j
GROUP BY j.key ORDER BY min(j.id);
```

|     dataset      |  column_name  | row_count | distinct_non_null | null_count | null_pct |
|------------------|---------------|----------:|------------------:|-----------:|---------:|
| customer_reviews | review_id     | 1800      | 1800              | 0          | 0.0      |
| customer_reviews | posted_at     | 1800      | 1798              | 0          | 0.0      |
| customer_reviews | customer_name | 1800      | 619               | 0          | 0.0      |
| customer_reviews | customer_ref  | 1800      | 674               | 0          | 0.0      |
| customer_reviews | fish          | 1800      | 10                | 146        | 8.11     |
| customer_reviews | rating        | 1800      | 5                 | 0          | 0.0      |
| customer_reviews | title         | 1800      | 11                | 0          | 0.0      |
| customer_reviews | text          | 1800      | 162               | 0          | 0.0      |
| customer_reviews | likes         | 1800      | 54                | 0          | 0.0      |
| customer_reviews | photo         | 1800      | 570               | 1230       | 68.33    |
| customer_reviews | photo.file    | 1800      | 570               | 1230       | 68.33    |
| customer_reviews | photo.tags    | 1800      | 426               | 1230       | 68.33    |
| customer_reviews | photo.width   | 1800      | 1                 | 1230       | 68.33    |
| customer_reviews | photo.height  | 1800      | 1                 | 1230       | 68.33    |

## 2A. fish_market_sales

```sql
CREATE OR REPLACE TEMP VIEW prof_fish_market_sales AS
SELECT to_json(s) AS doc
FROM read_csv('data/raw/fish_market_sales.csv', all_varchar = true) AS s;
```

## 2B. Row counts for fish_market_sales

```sql
SELECT 'fish_market_sales' AS dataset, count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_fish_market_sales;
```

|      dataset      | row_count | unique_rows | extra_copies |
|-------------------|----------:|------------:|-------------:|
| fish_market_sales | 17005     | 16904       | 101          |

## 2C. Column counts for fish_market_sales

```sql
SELECT 'fish_market_sales' AS dataset, j.key AS column_name, count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_fish_market_sales, LATERAL json_each(doc) AS j
GROUP BY j.key ORDER BY min(j.id);
```

|      dataset      |   column_name    | row_count | distinct_non_null | null_count | null_pct |
|-------------------|------------------|----------:|------------------:|-----------:|---------:|
| fish_market_sales | Order ID         | 17005     | 9631              | 0          | 0.0      |
| fish_market_sales | Order Date       | 17005     | 9182              | 0          | 0.0      |
| fish_market_sales | Customer Name    | 17005     | 1103              | 0          | 0.0      |
| fish_market_sales | Email            | 17005     | 899               | 507        | 2.98     |
| fish_market_sales | Phone            | 17005     | 1350              | 343        | 2.02     |
| fish_market_sales | Delivery Address | 17005     | 772               | 9358       | 55.03    |
| fish_market_sales | Postcode         | 17005     | 1446              | 9358       | 55.03    |
| fish_market_sales | Fish             | 17005     | 47                | 0          | 0.0      |
| fish_market_sales | Quantity         | 17005     | 28                | 0          | 0.0      |
| fish_market_sales | Unit Price       | 17005     | 36                | 0          | 0.0      |
| fish_market_sales | Discount         | 17005     | 1                 | 15892      | 93.45    |
| fish_market_sales | Line Total       | 17005     | 292               | 0          | 0.0      |
| fish_market_sales | Sales Channel    | 17005     | 11                | 0          | 0.0      |
| fish_market_sales | Store            | 17005     | 3                 | 0          | 0.0      |
| fish_market_sales | Payment Method   | 17005     | 3                 | 0          | 0.0      |
| fish_market_sales | Notes            | 17005     | 6                 | 14016      | 82.42    |

## 3A. fish_catalogue

```sql
CREATE OR REPLACE TEMP VIEW prof_fish_catalogue AS
SELECT to_json(f) AS doc
FROM read_json_auto('data/reference/fish_catalogue.json', format = 'array') AS f;
```

## 3B. Row counts for fish_catalogue

```sql
SELECT 'fish_catalogue' AS dataset, count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_fish_catalogue;
```

|    dataset     | row_count | unique_rows | extra_copies |
|----------------|----------:|------------:|-------------:|
| fish_catalogue | 10        | 10          | 0            |

## 3C. Column counts for fish_catalogue

```sql
SELECT 'fish_catalogue' AS dataset, j.key AS column_name, count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_fish_catalogue, LATERAL json_each(doc) AS j
GROUP BY j.key ORDER BY min(j.id);
```

|    dataset     |  column_name  | row_count | distinct_non_null | null_count | null_pct |
|----------------|---------------|----------:|------------------:|-----------:|---------:|
| fish_catalogue | fish_id       | 10        | 10                | 0          | 0.0      |
| fish_catalogue | name          | 10        | 10                | 0          | 0.0      |
| fish_catalogue | category      | 10        | 3                 | 0          | 0.0      |
| fish_catalogue | origin        | 10        | 8                 | 0          | 0.0      |
| fish_catalogue | unit          | 10        | 3                 | 0          | 0.0      |
| fish_catalogue | msc_certified | 10        | 2                 | 0          | 0.0      |

## 4A. price_list

```sql
CREATE OR REPLACE TEMP VIEW prof_price_list AS
SELECT to_json(p) AS doc
FROM read_json_auto('data/reference/price_list.json', format = 'array') AS p;
```

## 4B. Row counts for price_list

```sql
SELECT 'price_list' AS dataset, count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_price_list;
```

|  dataset   | row_count | unique_rows | extra_copies |
|------------|----------:|------------:|-------------:|
| price_list | 19        | 19          | 0            |

## 4C. Column counts for price_list

```sql
SELECT 'price_list' AS dataset, j.key AS column_name, count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_price_list, LATERAL json_each(doc) AS j
GROUP BY j.key ORDER BY min(j.id);
```

|  dataset   | column_name | row_count | distinct_non_null | null_count | null_pct |
|------------|-------------|----------:|------------------:|-----------:|---------:|
| price_list | fish_id     | 19        | 10                | 0          | 0.0      |
| price_list | fish        | 19        | 10                | 0          | 0.0      |
| price_list | price_gbp   | 19        | 18                | 0          | 0.0      |
| price_list | valid_from  | 19        | 4                 | 0          | 0.0      |
| price_list | valid_to    | 19        | 3                 | 10         | 52.63    |

## 5A. stores

```sql
CREATE OR REPLACE TEMP VIEW prof_stores AS
SELECT to_json(t) AS doc
FROM read_csv('data/reference/stores.csv', all_varchar = true) AS t;
```

## 5B. Row counts for stores

```sql
SELECT 'stores' AS dataset, count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_stores;
```

| dataset | row_count | unique_rows | extra_copies |
|---------|----------:|------------:|-------------:|
| stores  | 3         | 3           | 0            |

## 5C. Column counts for stores

```sql
SELECT 'stores' AS dataset, j.key AS column_name, count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_stores, LATERAL json_each(doc) AS j
GROUP BY j.key ORDER BY min(j.id);
```

| dataset |    column_name    | row_count | distinct_non_null | null_count | null_pct |
|---------|-------------------|----------:|------------------:|-----------:|---------:|
| stores  | store_id          | 3         | 3                 | 0          | 0.0      |
| stores  | store_name        | 3         | 3                 | 0          | 0.0      |
| stores  | area              | 3         | 3                 | 0          | 0.0      |
| stores  | postcode_district | 3         | 3                 | 0          | 0.0      |
| stores  | opened_on         | 3         | 3                 | 0          | 0.0      |

## 6A. order_events

```sql
CREATE OR REPLACE TEMP VIEW prof_order_events AS
SELECT to_json(e) AS doc
FROM read_json_auto('data/stream/order_events.jsonl', format = 'newline_delimited') AS e;
```

## 6B. Row counts for order_events

```sql
SELECT 'order_events' AS dataset, count(*) AS row_count,
    count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_order_events;
```

|   dataset    | row_count | unique_rows | extra_copies |
|--------------|----------:|------------:|-------------:|
| order_events | 3000      | 3000        | 0            |

## 6C. Column counts for order_events

```sql
SELECT 'order_events' AS dataset, j.key AS column_name, count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_order_events, LATERAL json_each(doc) AS j
GROUP BY j.key ORDER BY min(j.id);
```

|   dataset    |  column_name   | row_count | distinct_non_null | null_count | null_pct |
|--------------|----------------|----------:|------------------:|-----------:|---------:|
| order_events | event_id       | 3000      | 3000              | 0          | 0.0      |
| order_events | event_time     | 3000      | 2878              | 0          | 0.0      |
| order_events | event_type     | 3000      | 1                 | 0          | 0.0      |
| order_events | order_id       | 3000      | 1308              | 0          | 0.0      |
| order_events | channel        | 3000      | 3                 | 0          | 0.0      |
| order_events | store_id       | 3000      | 3                 | 0          | 0.0      |
| order_events | fish_id        | 3000      | 10                | 0          | 0.0      |
| order_events | quantity       | 3000      | 3                 | 0          | 0.0      |
| order_events | unit_price_gbp | 3000      | 9                 | 0          | 0.0      |

## 7A. Combine all six temporary views.

```sql
CREATE OR REPLACE TEMP VIEW prof_sources AS
SELECT 'customer_reviews' AS dataset, doc FROM prof_customer_reviews
UNION ALL
SELECT 'fish_market_sales' AS dataset, doc FROM prof_fish_market_sales
UNION ALL
SELECT 'fish_catalogue' AS dataset, doc FROM prof_fish_catalogue
UNION ALL
SELECT 'price_list' AS dataset, doc FROM prof_price_list
UNION ALL
SELECT 'stores' AS dataset, doc FROM prof_stores
UNION ALL
SELECT 'order_events' AS dataset, doc FROM prof_order_events;
```

## 7B. Summary for all datasets

```sql
CREATE OR REPLACE TEMP VIEW prof_summary AS
SELECT dataset, count(*) AS row_count, count(DISTINCT doc) AS unique_rows,
    count(*) - count(DISTINCT doc) AS extra_copies
FROM prof_sources GROUP BY dataset ORDER BY dataset;

SELECT * FROM prof_summary;
```

|      dataset      | row_count | unique_rows | extra_copies |
|-------------------|----------:|------------:|-------------:|
| customer_reviews  | 1800      | 1800        | 0            |
| fish_catalogue    | 10        | 10          | 0            |
| fish_market_sales | 17005     | 16904       | 101          |
| order_events      | 3000      | 3000        | 0            |
| price_list        | 19        | 19          | 0            |
| stores            | 3         | 3           | 0            |

## 7C. Column counts for all datasets

```sql
CREATE OR REPLACE TEMP VIEW prof_columns AS
SELECT dataset, j.key AS column_name, count(*) AS row_count,
    count(DISTINCT j.value) FILTER (WHERE j.type <> 'NULL') AS distinct_non_null,
    countif(j.type = 'NULL') AS null_count,
    round(100.0 * countif(j.type = 'NULL') / count(*), 2) AS null_pct
FROM prof_sources, LATERAL json_each(doc) AS j
GROUP BY dataset, j.key ORDER BY dataset, min(j.id);

SELECT * FROM prof_columns;
```

|      dataset      |    column_name    | row_count | distinct_non_null | null_count | null_pct |
|-------------------|-------------------|----------:|------------------:|-----------:|---------:|
| customer_reviews  | review_id         | 1800      | 1800              | 0          | 0.0      |
| customer_reviews  | posted_at         | 1800      | 1798              | 0          | 0.0      |
| customer_reviews  | customer_name     | 1800      | 619               | 0          | 0.0      |
| customer_reviews  | customer_ref      | 1800      | 674               | 0          | 0.0      |
| customer_reviews  | fish              | 1800      | 10                | 146        | 8.11     |
| customer_reviews  | rating            | 1800      | 5                 | 0          | 0.0      |
| customer_reviews  | title             | 1800      | 11                | 0          | 0.0      |
| customer_reviews  | text              | 1800      | 162               | 0          | 0.0      |
| customer_reviews  | likes             | 1800      | 54                | 0          | 0.0      |
| customer_reviews  | photo             | 1800      | 570               | 1230       | 68.33    |
| customer_reviews  | photo.file        | 1800      | 570               | 1230       | 68.33    |
| customer_reviews  | photo.tags        | 1800      | 426               | 1230       | 68.33    |
| customer_reviews  | photo.width       | 1800      | 1                 | 1230       | 68.33    |
| customer_reviews  | photo.height      | 1800      | 1                 | 1230       | 68.33    |
| fish_catalogue    | fish_id           | 10        | 10                | 0          | 0.0      |
| fish_catalogue    | name              | 10        | 10                | 0          | 0.0      |
| fish_catalogue    | category          | 10        | 3                 | 0          | 0.0      |
| fish_catalogue    | origin            | 10        | 8                 | 0          | 0.0      |
| fish_catalogue    | unit              | 10        | 3                 | 0          | 0.0      |
| fish_catalogue    | msc_certified     | 10        | 2                 | 0          | 0.0      |
| fish_market_sales | Order ID          | 17005     | 9631              | 0          | 0.0      |
| fish_market_sales | Order Date        | 17005     | 9182              | 0          | 0.0      |
| fish_market_sales | Customer Name     | 17005     | 1103              | 0          | 0.0      |
| fish_market_sales | Email             | 17005     | 899               | 507        | 2.98     |
| fish_market_sales | Phone             | 17005     | 1350              | 343        | 2.02     |
| fish_market_sales | Delivery Address  | 17005     | 772               | 9358       | 55.03    |
| fish_market_sales | Postcode          | 17005     | 1446              | 9358       | 55.03    |
| fish_market_sales | Fish              | 17005     | 47                | 0          | 0.0      |
| fish_market_sales | Quantity          | 17005     | 28                | 0          | 0.0      |
| fish_market_sales | Unit Price        | 17005     | 36                | 0          | 0.0      |
| fish_market_sales | Discount          | 17005     | 1                 | 15892      | 93.45    |
| fish_market_sales | Line Total        | 17005     | 292               | 0          | 0.0      |
| fish_market_sales | Sales Channel     | 17005     | 11                | 0          | 0.0      |
| fish_market_sales | Store             | 17005     | 3                 | 0          | 0.0      |
| fish_market_sales | Payment Method    | 17005     | 3                 | 0          | 0.0      |
| fish_market_sales | Notes             | 17005     | 6                 | 14016      | 82.42    |
| order_events      | event_id          | 3000      | 3000              | 0          | 0.0      |
| order_events      | event_time        | 3000      | 2878              | 0          | 0.0      |
| order_events      | event_type        | 3000      | 1                 | 0          | 0.0      |
| order_events      | order_id          | 3000      | 1308              | 0          | 0.0      |
| order_events      | channel           | 3000      | 3                 | 0          | 0.0      |
| order_events      | store_id          | 3000      | 3                 | 0          | 0.0      |
| order_events      | fish_id           | 3000      | 10                | 0          | 0.0      |
| order_events      | quantity          | 3000      | 3                 | 0          | 0.0      |
| order_events      | unit_price_gbp    | 3000      | 9                 | 0          | 0.0      |
| price_list        | fish_id           | 19        | 10                | 0          | 0.0      |
| price_list        | fish              | 19        | 10                | 0          | 0.0      |
| price_list        | price_gbp         | 19        | 18                | 0          | 0.0      |
| price_list        | valid_from        | 19        | 4                 | 0          | 0.0      |
| price_list        | valid_to          | 19        | 3                 | 10         | 52.63    |
| stores            | store_id          | 3         | 3                 | 0          | 0.0      |
| stores            | store_name        | 3         | 3                 | 0          | 0.0      |
| stores            | area              | 3         | 3                 | 0          | 0.0      |
| stores            | postcode_district | 3         | 3                 | 0          | 0.0      |
| stores            | opened_on         | 3         | 3                 | 0          | 0.0      |
