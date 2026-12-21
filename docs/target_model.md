# Target model

A suggested gold layer to aim for. You may change it, as long as you can explain why.

## Layers

| Layer | What it holds | Rules |
|---|---|---|
| **Bronze** | Every source exactly as received, plus load metadata (source file or API call, load time) | Append only, never edited, any format |
| **Silver** | Cleaned, typed, de-duplicated and conformed data: one fish name, one channel vocabulary, real dates and numbers, a customer key | Rows that fail checks go to a quarantine table with the reason |
| **Gold** | The star schema below, ready for BI and ML | Business-friendly names, documented, tested |

## Gold star schema

```mermaid
erDiagram
    fact_sales }o--|| dim_date : "order_date_key"
    fact_sales }o--|| dim_customer : "customer_key"
    fact_sales }o--|| dim_fish : "fish_key"
    fact_sales }o--|| dim_store : "store_key"
    fact_sales }o--|| dim_channel : "channel_key"
    fact_reviews }o--|| dim_date : "posted_date_key"
    fact_reviews }o--|| dim_customer : "customer_key"
    fact_reviews }o--|| dim_fish : "fish_key"

    fact_sales {
        string order_id
        int order_date_key
        int customer_key
        int fish_key
        int store_key
        int channel_key
        int quantity
        decimal unit_price_gbp
        decimal discount_pct
        decimal line_total_gbp
        boolean is_refund
    }
    fact_reviews {
        string review_id
        int posted_date_key
        int customer_key
        int fish_key
        int rating
        int likes
        boolean has_photo
        decimal sentiment_score
    }
    dim_customer {
        int customer_key
        string customer_id
        string name
        string email
        string postcode
        string delivery_address
        date valid_from
        date valid_to
        boolean is_current
    }
    dim_fish {
        int fish_key
        string fish_id
        string name
        string category
        decimal list_price_gbp
        date valid_from
        date valid_to
        boolean is_current
    }
    dim_date {
        int date_key
        date date
        string day_name
        int week
        int month
        int quarter
        int year
    }
    dim_store {
        int store_key
        string store_id
        string store_name
        string area
    }
    dim_channel {
        int channel_key
        string channel
    }
```

## Grain

- `fact_sales`: one row per fish type per order (the spreadsheet's grain, after removing duplicates). Refunds stay in, flagged with `is_refund`.
- `fact_reviews`: one row per review. `sentiment_score` is optional (module 13).

## Slowly changing dimensions

- `dim_customer` is **type 2**: a new row each time a customer's address changes, so every sale joins to the address that was true on the day. You first have to decide what a "customer" is, because the spreadsheet has no ID.
- `dim_fish` is **type 2** on `list_price_gbp`, built from `price_list.json`. When carp drops from £35 to £15 on 6 July 2024, the old row gets `valid_to = 2024-07-05` and a new row starts.

## Hints

- Conform fish names against `fish_catalogue.json` before you join anything.
- Compare the spreadsheet's `Unit Price` with the price list for the same date. Disagreements are worth a test.
- A customer key built from a normalised email, falling back to phone, is a reasonable start. Then check the namesakes.
- Reviews carry `customer_ref`, a SHA-256 hash of the customer's email. Hash your normalised emails the same way to fill `fact_reviews.customer_key`; don't match reviews on name, because some customers share one.
