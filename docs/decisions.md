# Decision 001
- Date: 2026-12-21
- Options: AWS, Azure, Localhost(Mac)
- Decision: AWS
- Why:
  - Learn a few relevant AWS modules
  - Learn about Serverless Computing
  - Be able to use pipelines provided by AWS
- Consequences:
  - A slightly longer learning curve beyond scope of this training
  - Challenge not to hit the upper billing limit of 30$

# Decision 002
- Date: 2026-12-22
- Options: src/ layout from the main README, or the layout your tools expect (a dbt project, a Dagster project, a Databricks asset
bundle).
- Decision: src/ layout from the main README.
- Why:
  - Simple hierarchy
  - Scripts, Source code and tests are segregated.
  - Layout seems easily deployable in docker/AWS/Azure virtual containers.
  - Simple and easy to work locally.
- Consequences:
  - Might involve quite a few relative references in source code and test files.

## Decision 003 — Customer address history

**22 December 2026 · dim_customer · SCD Type 2**

Keep a new customer dimension row for each observed change of delivery address. This preserves the delivery area associated with past sales when a customer moves. The [sales profile](profiling.md) shows 47 email addresses associated with more than one delivery address. An observed delivery destination is evidence of where an order was sent, not proof of a residential move.

- Keep the [customer_id](customer-identity.md) stable and assign each version a new `customer_key`. Compare the full normalised address and postcode in restricted storage. Expose only the postcode district in gold.
- Start the new version on the first order date showing the changed address. End the previous version on the preceding day. A blank walk-in address or a formatting change leaves the current version unchanged.
- Preserve an unknown-address version for earlier activity. Flag conflicting addresses on the same date for review because some orders lack times. A review inherits the customer version observed by its posting date.

## Decision 004 — Fish list price history

**22 December 2026 · dim_fish · SCD Type 2**

Create a new `fish_key` whenever the list price changes and retain the stable `fish_id`. This allows price comparisons across time while preserving the price applicable to each sale or review. Keep the actual charged unit price in `fact_sales` even when it differs from the list price.

### Carp on 6 July 2024

The [price list](../data/reference/price_list.json) and [catalogue](../data/reference/fish_catalogue.json) give these two versions. The surrogate keys are illustrative.

| fish_key | fish_id | name | category | list_price_gbp | valid_from | valid_to | is_current |
|---:|---|---|---|---:|---|---|---|
| 501 | F05 | Carp | Freshwater | 35.00 | 2024-01-01 | 2024-07-05 | false |
| 502 | F05 | Carp | Freshwater | 15.00 | 2024-07-06 | NULL | true |

Both rows retain UK farmed origin, whole fish units and `msc_certified = false`. A sale on 5 July uses key 501. A sale on 6 July uses key 502. Group by `fish_id` to compare the same product across the £20 price drop.

### Rules for both Type 2 dimensions

Use inclusive dates. Resolve each fact using its order or posting date and the stable business ID. Require exactly one matching version. Enforce unique business ID and start date pairs, no overlapping periods and one current row per active business ID. Only the current row has a null end date. Recheck affected fact keys after backdated corrections.

```sql
SELECT fish_key, list_price_gbp
FROM dim_fish
WHERE fish_id = 'F05'
  AND DATE '2024-07-06' >= valid_from
  AND (valid_to IS NULL OR DATE '2024-07-06' <= valid_to);
```

The [gold schema](gold-er-diagram.md) uses Type 1 for store and channel corrections, which overwrite the prior labels. Calendar attributes in `dim_date` are fixed (Type 0).
