# Fish market operational database Schema(3NF)



```mermaid
erDiagram
    CUSTOMER |o..o{ SALES_ORDER : places
    DELIVERY_ADDRESS |o..o{ SALES_ORDER : receives
    STORE ||..o{ SALES_ORDER : fulfils
    SALES_CHANNEL ||..o{ SALES_ORDER : receives
    PAYMENT_METHOD |o..o{ SALES_ORDER : pays_for
    SALES_ORDER ||..|{ ORDER_LINE : contains
    FISH ||..o{ ORDER_LINE : appears_on
    FISH ||--o{ LIST_PRICE : has
    ORDER_LINE ||..o{ ORDER_EVENT : generates
    CUSTOMER ||..o{ REVIEW : writes
    FISH |o..o{ REVIEW : concerns
    REVIEW ||--o| REVIEW_PHOTO : includes
    REVIEW_PHOTO ||--o{ PHOTO_TAG : carries

    CUSTOMER {
        bigint customer_id PK
        string customer_ref UK
        string customer_name
        string email
        string phone
    }
    DELIVERY_ADDRESS {
        bigint address_id PK
        string address_line
        string postcode
    }
    STORE {
        string store_id PK
        string store_name
        string area
        string postcode_district
        date opened_on
    }
    SALES_CHANNEL {
        string channel_code PK
        string channel_name UK
    }
    PAYMENT_METHOD {
        string method_code PK
        string method_name UK
    }
    SALES_ORDER {
        bigint order_id PK
        string source_system
        string source_order_id
        date order_date
        time order_time
        bigint customer_id FK
        bigint address_id FK
        string store_id FK
        string channel_code FK
        string method_code FK
    }
    ORDER_LINE {
        bigint line_id PK
        bigint order_id FK
        int line_number
        string fish_id FK
        int quantity
        decimal unit_price_gbp
        decimal discount_pct
        string notes
    }
    FISH {
        string fish_id PK
        string name UK
        string category
        string origin
        string unit
        boolean msc_certified
    }
    LIST_PRICE {
        string fish_id PK, FK
        date valid_from PK
        date valid_to
        decimal price_gbp
    }
    ORDER_EVENT {
        string event_id PK
        bigint line_id FK
        timestamp event_time
        string event_type
    }
    REVIEW {
        string review_id PK
        bigint customer_id FK
        string fish_id FK
        timestamp posted_at
        int rating
        string title
        string review_text
        int likes
    }
    REVIEW_PHOTO {
        string review_id PK, FK
        string file_path
        int width
        int height
    }
    PHOTO_TAG {
        string review_id PK, FK
        int tag_position PK
        string tag
    }
```



## Source mapping

| Source | Operational tables populated |
|---|---|
| `raw/fish_market_sales.csv` | CUSTOMER, DELIVERY_ADDRESS, SALES_ORDER, ORDER_LINE, SALES_CHANNEL, PAYMENT_METHOD |
| `raw/customer_reviews.jsonl` | CUSTOMER, REVIEW, REVIEW_PHOTO, PHOTO_TAG |
| `reference/fish_catalogue.json` | FISH |
| `reference/price_list.json` | LIST_PRICE |
| `reference/stores.csv` | STORE |
| `stream/order_events.jsonl` | SALES_ORDER, ORDER_LINE, ORDER_EVENT, SALES_CHANNEL |
