# Decision 001 — AWS with Amazon S3 and AWS Lambda

**Accepted 21 December 2026 · Updated 23 December 2026**

Use **Amazon S3 for bronze storage** and **AWS Lambda for on-demand batch ingestion** in London (`eu-west-2`). Keep the local implementation for development and replay tests.

We considered AWS, Azure and a local-only deployment. AWS gives the team hands-on experience with serverless ingestion. S3 keeps source snapshots and load metadata available between runs. Lambda suits these small, intermittent batches without requiring an always-on server.

| Component | Responsibility |
|---|---|
| Amazon S3 | Store incoming fixtures, unchanged bronze files and API responses, manifests, watermarks and run reports in a private, encrypted, versioned bucket. |
| FileLoader Lambda | Copy the five source files from `incoming/` to `bronze/files/` and skip previously committed checksums. |
| ApiLoader Lambda | Sign HTTPS requests, follow review pagination, retry transient failures and write responses to `bronze/api/`. Advance the review watermark after the manifest commits. |
| API Gateway and MockApi Lambda | Authenticate requests with IAM and serve the mock endpoints from S3 so ingestion can run independently of a developer’s laptop. |
| AWS SAM and CloudWatch | Deploy the stack from the [SAM template](../template.yaml) and retain execution logs for 14 days. |

**Consequences.** The team must manage IAM permissions and keep batches within Lambda memory and runtime limits. Monitor storage, requests, execution and logging against the $30 training budget. The bucket and its object versions remain after stack deletion and can continue to incur storage costs. See the [AWS deployment and verification guide](aws-bronze.md).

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

## Decision 005 — Bronze storage layout

**23 December 2026 · Module 4 · Accepted**

Bronze lives in `lake/bronze/` locally and under `s3://<fish-market-bucket>/bronze/` on AWS. Use the same bronze object paths in both environments. On AWS, separate manifests and run reports by loader under `_metadata/manifests/<source_type>/` and `_metadata/run_reports/<source_type>/` to scope IAM access. Keep `data/` as the original source directory. Git already ignores `lake/`.

### Object naming

```text
bronze/<source_type>/<dataset>/ingest_date=YYYY-MM-DD/batch_id=<batch_id>/<filename>
```

Use the UTC date when ingestion starts, even for older orders or late events. Generate one UUID per logical batch and reuse it for retries. The date groups arrivals for replay. The batch ID keeps multiple deliveries on the same day separate.

| Input | Prefix under bronze | File within the batch |
|---|---|---|
| `data/raw/fish_market_sales.csv` | `files/fish_market_sales/` | `fish_market_sales.csv` |
| `data/raw/customer_reviews.jsonl` | `files/customer_reviews/` | `customer_reviews.jsonl` |
| `data/reference/fish_catalogue.json` | `files/fish_catalogue/` | `fish_catalogue.json` |
| `data/reference/price_list.json` | `files/price_list/` | `price_list.json` |
| `data/reference/stores.csv` | `files/stores/` | `stores.csv` |
| `data/stream/order_events.jsonl` replay snapshot | `files/order_events/` | `order_events.jsonl` |
| API `/fish` and `/prices` | `api/fish/` and `api/prices/` | `response.json` |
| API `/reviews` | `api/reviews/` | `page_000001.json`, one file per page |
| Consumed order events | `stream/order_events/` | `part_000001.jsonl`, one file per micro-batch |

For example, a sales file received on 23 December 2026 could land at
`lake/bronze/files/fish_market_sales/ingest_date=2026-12-23/batch_id=4b45c2b9-b287-43c7-9ecb-b85674725b00/fish_market_sales.csv`.

The file loader archives the complete review JSONL independently of the paginated API feed. Use the API feed for incremental review processing. The file snapshot does not advance the API watermark. The original 24-object replay measurements below predate this addition. A fresh load now creates 25 objects.

### Preservation and replay

- Preserve original file bytes and API response bodies, including nulls and duplicate source rows. Clean records in silver. Keep snapshots separate from API and stream deliveries so downstream jobs can select one feed without double counting.
- Locally, store one manifest per batch at `_metadata/manifests/ingest_date=YYYY-MM-DD/batch_id=<batch_id>/manifest.json` under the lake root. Record source names or endpoints, destination paths, SHA-256 checksums, UTC ingestion timestamps, batch ID, record counts and status. Keeping metadata outside bronze prevents data scans from reading manifests as records.
- Skip a file already committed for the same source type, dataset and checksum, even on a later date. Preserve changed files in a new batch. Publish a successful manifest only after all expected objects have been written and verified. Downstream readers use successful manifests only.
- Keep review watermarks in `_metadata/watermarks/`, stream checkpoints in `_metadata/checkpoints/` and run summaries in `_metadata/run_reports/`. Advance progress only after the batch succeeds. Deduplicate replayed stream deliveries by `event_id`.

## Decision 006 — Incremental review watermark

**23 December 2026 · Module 4 · Accepted**

The [AWS loader](../src/ingestion/aws_bronze.py) stores the maximum committed review `posted_at` and its batch ID in `s3://<fish-market-bucket>/_metadata/watermarks/reviews.json`. The [local loader](../src/ingestion/land_api.py) uses `lake/_metadata/watermarks/reviews.json`. Keep the API's timestamp format and use one writer per lake. The first load without history requests all pages. Every later request includes the same exclusive `since` value throughout pagination. Fish and prices remain full snapshots.

- Validate every page and the total count before writing responses. A failed request after retries leaves the previous watermark unchanged. Restart from page one with the previous cutoff.
- Verify the files, publish the success manifest, then atomically replace the watermark. Ignore files without a success manifest. If the process stops between publishing and replacing the watermark, the next run recovers the maximum from committed manifests. For older batches without that field, verify the page checksums and read their timestamps.
- Empty review results leave the watermark unchanged. To replay a historical period, use a separate test lake because the loader recovers deleted checkpoints from manifests.
- This assumes the mock feed is append-only in timestamp order. Reviews added later at or before the committed timestamp require a backfill because the API uses a strict greater-than filter.

## Decision 007 — Bronze replay checks

**23 December 2026 · Module 4 · Accepted**

Skip committed file deliveries by dataset and SHA-256 checksum. For the API, skip unchanged responses by source endpoint and SHA-256 checksum and fetch reviews after the committed watermark. Preserve repeated rows inside the source CSV for silver to reconcile.

With the mock API running and inputs unchanged, run `.venv/bin/python src/ingestion/check_idempotency.py` from the repository root. The [check](../src/ingestion/check_idempotency.py) runs both loaders twice in the local lake and twice in a separate temporary lake. It compares bronze paths and checksums, manifest contents and the review watermark across the replay. It also checks for duplicate review IDs and missing or uncommitted objects.

| Starting state | Run | New batches | Bronze files | Manifests | Unique reviews |
|---|---:|---:|---:|---:|---:|
| Existing lake | 1 | 0 | 24 | 2 | 1,800 |
| Existing lake | 2 | 0 | 24 | 2 | 1,800 |
| Empty temporary lake | 1 | 2 | 24 | 2 | 1,800 |
| Temporary lake replay | 2 | 0 | 24 | 2 | 1,800 |

The temporary runs recovered from three HTTP 503 responses. Both replays left the stored data and checkpoint unchanged. This test covers sequential runs with a single writer.
