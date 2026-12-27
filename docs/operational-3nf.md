# Fish market operational database (3NF)

An order records who bought from which store and how they paid. Each line records one fish product, the quantity and the price actually charged. The catalogue maintains price history independently so a price change leaves previous sales intact.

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

Solid lines indicate that the parent key forms part of the child primary key. Dashed lines indicate an independent child key. A circle marks an optional relationship. For example, a review may have no fish and at most one photo.

## Integrity rules and design choices

- **Orders.** Enforce uniqueness on `(source_system, source_order_id)` and `(order_id, line_number)`. Each recorded order has at least one line. Assign a separate line ID even when the same product appears twice. Keep notes on lines because 412 orders have more than one distinct non-null note.
- **Incomplete records.** An order may lack a resolved customer, payment method or delivery address. Walk-ins need no delivery address. Allow missing times for date-only sales and unknown order dates for stream-only orders. An event timestamp records when the event occurred.
- **Customers and delivery.** Use a generated customer ID. Keep the nullable, unique review reference as an external identifier. Names can be shared. An order points to the address used at purchase. Create a new address row when a customer moves so previous orders keep their original destination.
- **Pricing.** Use inclusive price periods with no overlap per fish and at most one open-ended period. A null end date means the period remains open. Keep the charged price on the line because it can differ from the list price. Derive the line total as `round(quantity × unit_price_gbp × (1 − discount_pct / 100), 2)`. Retain original spreadsheet totals in the source for audit. Use signed, nonzero quantities for sales and refunds. A blank sales discount means zero. Leave an unreported stream discount unknown.
- **Events.** Deduplicate on `event_id`. For each new line-creation event, create a line and link its generated ID to the event in the same transaction. The stream supplies no line ID. Its 3,000 events contain only 2,676 distinct order and fish pairs. Store, channel and product are reachable through the line and order.
- **Reviews.** Require a customer, allow an unspecified fish and enforce ratings from 1 to 5 and nonnegative likes. There is no source link to an individual order. The optional photo shares its review's key. Store one tag per position to preserve array order and keep each value atomic.

## Source mapping

| Source | Operational tables populated |
|---|---|
| `raw/fish_market_sales.csv` | CUSTOMER, DELIVERY_ADDRESS, SALES_ORDER, ORDER_LINE, SALES_CHANNEL, PAYMENT_METHOD |
| `raw/customer_reviews.jsonl` | CUSTOMER, REVIEW, REVIEW_PHOTO, PHOTO_TAG |
| `reference/fish_catalogue.json` | FISH |
| `reference/price_list.json` | LIST_PRICE |
| `reference/stores.csv` | STORE |
| `stream/order_events.jsonl` | SALES_ORDER, ORDER_LINE, ORDER_EVENT, SALES_CHANNEL |

Paths are relative to `data/`. Resolve store names and fish aliases against the reference tables during import. See the [entity inventory](business-entities.md) and [profiling evidence](profiling.md).
