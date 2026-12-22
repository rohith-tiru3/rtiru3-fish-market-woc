# Fish market business entities

Each sales spreadsheet row describes an order line and repeats information about the order, customer and store. The stream records line creation. A review describes a customer's feedback and has no order identifier.

## Source files and what each record represents

| Label | File | One record represents |
|---|---|---|
| Sales | [data/raw/fish_market_sales.csv](../data/raw/fish_market_sales.csv) | One recorded sale or refund line, with order and customer details repeated. |
| Reviews | [data/raw/customer_reviews.jsonl](../data/raw/customer_reviews.jsonl) | One review with an optional nested photo. |
| Catalogue | [data/reference/fish_catalogue.json](../data/reference/fish_catalogue.json) | One fish product. |
| Prices | [data/reference/price_list.json](../data/reference/price_list.json) | One list price for a product over a validity period. |
| Stores | [data/reference/stores.csv](../data/reference/stores.csv) | One physical store. |
| Events | [data/stream/order_events.jsonl](../data/stream/order_events.jsonl) | One order-line creation event. |

## How to read the keys

The tables describe 12 entities, including two lookup values (sales channel and payment method). Source identifiers such as `review_id` distinguish records within their originating system. A candidate based on observed uniqueness needs a business rule before it can be enforced.

## Customers and feedback

| Entity | Natural key or source identifier | Other attributes by source |
|---|---|---|
| Customer | Reviews supply `customer_ref`. Sales have no guaranteed customer key. Normalised `Email` is a candidate when present. | Sales — `Customer Name`, `Email`, `Phone`. Reviews — `customer_name`. |
| Delivery address | No guaranteed natural key or address ID. Normalised address and postcode are a candidate pair for a location. | Sales — `Delivery Address`, `Postcode`. The order links the customer to the address used at purchase. |
| Customer review | Reviews — `review_id` | Reviews — `posted_at`, `customer_ref`, `customer_name`, optional `fish`, `rating`, `title`, `text`, `likes`. |
| Review photo | No independent natural key. Reviews — parent `review_id` identifies the single optional photo. `photo.file` is unique in this extract. | Reviews — `photo.file`, `photo.tags`, `photo.width`, `photo.height`. |

## Products and prices

| Entity | Natural key or source identifier | Other attributes by source |
|---|---|---|
| Fish product | Catalogue — `fish_id`, also present in Prices and Events | Catalogue — `name`, `category`, `origin`, `unit`, `msc_certified`. Sales — `Fish`. Reviews and Prices — `fish`. |
| List price period | Prices — (`fish_id`, `valid_from`) | Prices — `price_gbp`, `valid_to`, repeated fish name in `fish`. A null end date means the price remains open-ended. |
| Store | Stores — `store_id`, also present in Events | Stores — `store_name`, `area`, `postcode_district`, `opened_on`. Sales — `Store` matches the store name. |

## Orders and sales

| Entity | Natural key or source identifier | Other attributes by source |
|---|---|---|
| Order | Sales — `Order ID`. Events — `order_id`. Retain the source when combining feeds. | Sales — `Order Date`, customer and delivery details, `Store`, `Sales Channel`, `Payment Method`. Events — `store_id`, `channel`. |
| Order line | No explicit line ID. Sales — (`Order ID`, resolved fish ID) is unique after removing exact copies in this extract. Events have no guaranteed line key. | Sales — `Order ID`, `Fish`, `Quantity`, `Unit Price`, `Discount`, `Line Total`, `Notes`. Events — `order_id`, `fish_id`, `quantity`, `unit_price_gbp`. |
| Order event | Events — `event_id` | Events — `event_time`, `event_type`, `order_id`, `channel`, `store_id`, `fish_id`, `quantity`, `unit_price_gbp`. |
| Sales channel | Normalised channel name. No separate ID. | Sales — `Sales Channel`. Events — `channel`. Canonical values are Walk-in, Online and Phone. |
| Payment method | Method name. No separate ID. | Sales — `Payment Method` takes Card, Cash or Invoice. No payment transaction ID or settlement details are supplied. |

## Key checks and modelling implications

- **Customer identity.** 507 sales rows lack an email and 80 normalised names map to multiple emails. Hashing trimmed, lowercased sales emails with SHA-256 matches 1,798 of 1,800 reviews. A customer match alone cannot identify which order a review concerns.
- **Price history.** The 10 catalogue products have 19 distinct price periods. Join by fish ID and sale date to find the applicable list price. Keep the charged unit price on the line.
- **Order lines.** The 17,005 sales rows contain 101 extra copies. The remaining 16,904 lines have 16,904 distinct order and resolved fish pairs across 9,631 orders. In the stream, 3,000 unique events have only 2,676 such pairs. Use a dedicated line ID in an operational model and retain the event ID for event deduplication.
- **Order attributes.** Payment method is consistent within every sales order. In 412 orders, lines have multiple distinct non-null notes. Keep notes at line level. The 64 negative quantities marked `Refund` represent refund lines. No separate refund identifier or link to the original sale is supplied.
- **Source boundaries.** The 1,308 stream order IDs have no matches in Sales. An event timestamp describes line creation and does not establish order completion.

See [profiling results](profiling.md) for column counts, missing values and label mappings.
