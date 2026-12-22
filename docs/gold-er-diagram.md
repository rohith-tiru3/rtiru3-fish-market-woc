# Fish market gold star schema


## Grains

| Gold table | One row represents |
|---|---|
| `fact_sales` | One accepted, deduplicated sale or refund line. An order can contain multiple lines. |
| `fact_reviews` | One published review identified by `review_id`, with or without a named fish or photo. |
| `dim_date` | One calendar day, including days without activity. |
| `dim_customer` | One customer during one address period, including periods when the address is unknown. |
| `dim_fish` | One fish product during one list-price period. |
| `dim_store` | One store. |
| `dim_channel` | One standardised sales channel. |


## Gold-ER-Schema

```mermaid
erDiagram
    dim_date ||..o{ fact_sales : order_date_key
    dim_customer ||..o{ fact_sales : customer_key
    dim_fish ||..o{ fact_sales : fish_key
    dim_store ||..o{ fact_sales : store_key
    dim_channel ||..o{ fact_sales : channel_key
    dim_date ||..o{ fact_reviews : posted_date_key
    dim_customer ||..o{ fact_reviews : customer_key
    dim_fish ||..o{ fact_reviews : fish_key

    fact_sales {
        string sales_line_id PK
        string order_id
        int order_date_key FK
        int customer_key FK
        int fish_key FK
        int store_key FK
        int channel_key FK
        int quantity
        decimal unit_price_gbp
        decimal discount_pct
        decimal line_total_gbp
        boolean is_refund
    }
    fact_reviews {
        string review_id PK
        int posted_date_key FK
        int customer_key FK
        int fish_key FK
        int rating
        int likes
        boolean has_photo
        decimal sentiment_score
    }
    dim_date {
        int date_key PK
        date calendar_date UK
        string day_name
        int iso_week
        int iso_year
        int month
        int quarter
        int year
    }
    dim_customer {
        int customer_key PK
        string customer_id
        string postcode_district
        date valid_from
        date valid_to
        boolean is_current
    }
    dim_fish {
        int fish_key PK
        string fish_id
        string name
        string category
        string origin
        string unit
        boolean msc_certified
        decimal list_price_gbp
        date valid_from
        date valid_to
        boolean is_current
    }
    dim_store {
        int store_key PK
        string store_id UK
        string store_name
        string area
        string postcode_district
        date opened_on
    }
    dim_channel {
        int channel_key PK
        string channel UK
    }
```
