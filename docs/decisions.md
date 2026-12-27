# Decision 001 — AWS with Amazon S3 and AWS Lambda

**Accepted 21 December 2026 · Updated 23 December 2026**

Use **Amazon S3 for bronze storage** and **AWS Lambda for on-demand batch ingestion** in London (`eu-west-2`). Keep the local implementation for development and replay tests.

We considered AWS, Azure and a local-only deployment. AWS gives the team hands-on experience with serverless ingestion. S3 keeps source snapshots and load metadata available between runs. Lambda suits these small, intermittent batches without requiring an always-on server.

| Component | Responsibility |
|---|---|
| Amazon S3 | Store incoming fixtures, unchanged bronze files and API responses, manifests, watermarks and run reports in a private, encrypted, versioned bucket. |
| FileLoader Lambda | Copy the four source files from `incoming/` to `bronze/files/` and skip previously committed checksums. |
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

## Decision 008 — Lake layers, table naming and write access

**23 December 2026 · Module 5 · Accepted**

Use one S3 bucket in London with three top-level prefixes. The bucket name comes from the `LakeBucket` output of the `fish-market-bronze` stack. Mirror the prefixes under `lake/` for local development. The `incoming/` upload area and `_metadata/` control files sit outside the three layers.

**Only the pipeline writes layer data.** Developers and analysts may read where separately authorised. They submit corrections through the source and rerun the pipeline. They must never upload, edit or delete layer objects directly.

| Layer | Storage path | Permitted pipeline writer | Contents |
|---|---|---|---|
| Bronze | `bronze/<source_type>/<dataset>/ingest_date=<date>/batch_id=<uuid>/` | `FileLoaderRole` for `files/` and `ApiLoaderRole` for `api/` | Unchanged inputs and API responses from committed batches |
| Silver | `silver/<table>/` | `SilverPipelineRole` only | Cleaned, typed, validated records, rejected rows and duplicate audit records |
| Gold | `gold/<table>/` | `GoldPipelineRole` only | Reporting dimensions and facts built from silver |

### Table names

Use lowercase `snake_case` and the logical name `<layer>.<table>`. Keep dates, batch IDs, file extensions and storage formats out of table names.

- **Bronze** uses `<source_type>_<dataset>` to distinguish deliveries of the same business data. The current names are `bronze.files_fish_market_sales`, `bronze.files_stores`, `bronze.files_fish_catalogue`, `bronze.files_price_list`, `bronze.api_fish`, `bronze.api_prices` and `bronze.api_reviews`. Reserve `bronze.stream_order_events` for the future stream consumer.
- **Silver** uses canonical dataset names such as `silver.sales`, `silver.customers`, `silver.fish`, `silver.prices`, `silver.stores` and `silver.reviews`. Use `silver.sales_rejected` and `silver.sales_duplicates` for the exceptions defined in the [sales contract](silver-data-contract.md).
- **Gold** uses `fact_` for measures at a defined grain and `dim_` for descriptive tables. The [star schema](gold-er-diagram.md) defines `gold.fact_sales`, `gold.fact_reviews`, `gold.dim_date`, `gold.dim_customer`, `gold.dim_fish`, `gold.dim_store` and `gold.dim_channel`.

For example, `bronze.files_fish_market_sales` reads committed objects below `bronze/files/fish_market_sales/`. The transformation pipeline writes `silver.sales` under `silver/sales/` and later publishes `gold.fact_sales` under `gold/fact_sales/`. These are agreed logical names. Creating the folders does not register catalog tables or run transformations.

### Enforcement

The [SAM template](../template.yaml) denies object writes and deletes by principals outside the designated roles, using [AWS role ARN conditions](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_condition-keys.html#condition-keys-principalarn). Role policies limit writes to the assigned prefix. Silver can read bronze and its manifests. Gold can read silver. Neither transformation role has delete permissions. Limit who can pass the roles or modify pipeline code. The local mirror follows the same convention without AWS IAM enforcement.

## Decision 009 — Apache Iceberg for silver prices

**23 December 2026 · Module 5 · Accepted**

Use **Apache Iceberg v2** with Parquet data files in Amazon S3, the AWS Glue Data Catalog and Athena engine version 3. The first table is `silver.prices`. Bronze retains the original JSON. The [silver price loader](../src/transformation/silver_prices.py) runs as `SilverPipelineRole` and reads the latest checksum-verified file batch for `price_list.json`. It excludes the API copy so each price period is loaded once.

### Why Iceberg

Price corrections and new prices require two kinds of history. The dates in each row describe when the price applied to sales. Iceberg snapshots let us inspect what the table contained before a correction. Plain Parquet files alone would require separate commit and version tracking. Delta Lake also supports history. Iceberg fits the existing AWS stack because [Athena can create Iceberg v2 tables](https://docs.aws.amazon.com/athena/latest/ug/querying-iceberg-creating-tables.html) and query them through Glue.

### Table design

One row represents one fish product during one inclusive price period. The loader checks the logical key `(fish_id, valid_from)` and rejects overlapping periods. Keep the table unpartitioned because the initial snapshot contains just 19 rows.

| Column | Athena type | Rule |
|---|---|---|
| `fish_id` | VARCHAR | Required catalogue identifier |
| `fish` | VARCHAR | Required product name from the price list |
| `price_gbp` | DECIMAL(12,2) | Positive GBP list price with penny precision |
| `valid_from` | DATE | First day the price applies |
| `valid_to` | DATE | Last applicable day, or null for an open period |

The loader uses a single [Athena CREATE TABLE AS SELECT](https://docs.aws.amazon.com/athena/latest/ug/create-table-as.html) statement with typed values from this small reference file. It reads every row back for comparison. A rerun verifies the existing table without appending another copy or overwriting later edits. A changed source or table requires an explicit update decision. For larger sources, replace inline values with a staged relation. Retaining snapshots consumes storage, so define a retention policy before scheduling maintenance.

### Deployment and verification

In London (`eu-west-2`), the first invocation created `silver.prices` at `s3://fish-market-bronze-lake-1ntqfdml130c/silver/prices/`. The second invocation returned `VERIFIED`. Both used the same metadata file. The initial Iceberg snapshot ID is `5186791070516463334`. The table contained 19 rows for 10 fish, including 10 open price periods, and one snapshot after replay.

To verify against the original bronze source before making any price changes, invoke the [deployed function](../template.yaml) with the training profile.

```bash
aws lambda invoke --profile rtiru-solirius --region eu-west-2 \
  --function-name fish-market-bronze-silver-prices /tmp/silver-prices-result.json
cat /tmp/silver-prices-result.json
```

Inspect the current history in Athena using the AWS Glue catalog.

```sql
SELECT fish_id, fish, price_gbp, valid_from, valid_to
FROM silver.prices
ORDER BY fish_id, valid_from;
```

## Decision 010 — Orchestrate the batch with AWS Glue Workflows

Use one [Glue workflow](glue-workflow.md) to start the file and API loaders in parallel and gate silver on both successes. Keep the existing Lambda handlers and execute the DuckDB transformations in Glue Python shell jobs. This preserves the tested SQL and avoids provisioning a separate scheduler for the training pipeline. Each run writes its own S3 snapshots and publishes a report only after the stored gold database passes validation.

The workflow is on demand. Each run incurs Glue job startup time and compute charges. The current dataset fits on one worker, and the pipeline retains snapshots per run.

## Decision 011 — AWS CDK for infrastructure and GitHub Actions for CI/CD

**Accepted 27 December 2026 for [Module 8](../modules/08-iac-and-cicd.md).** The CDK application and [pull request workflow](../.github/workflows/pull-request.yml) are defined in the repository. The [dev deployment workflow](../.github/workflows/deploy-dev.yml) is defined. Hosted activation requires [repository and AWS setup](cdk-platform.md#continuous-deployment-on-merge).

### Decision and rationale

Use AWS CDK v2 with Python to define the fish market platform. GitHub Actions runs offline validation. The deployment workflow invokes the CDK CLI for reviewed changes. AWS CloudFormation manages stack state. Keep generated templates, packaged assets and credentials out of Git.

The work done so far already maintains ingestion, transformations and tests in Python. CDK lets us reuse constructs across six Glue jobs and test their dependencies alongside the pipeline. GitHub Actions puts the results on the pull request where reviewers decide whether to merge.


### Scope and delivery

The [CDK application](../src/infra/app.py) defines the three S3 lake layers, Lambda functions, API Gateway, Glue workflow and catalogue, Athena workgroup, least-privilege execution roles and monthly budget alerts. The [configuration](../cdk.json) defaults to `fish-market-dev` in London (`eu-west-2`). Set the prefix, environment and Region to provision a separate `demo` stack.

| Trigger | Checks and actions |
|---|---|
| Every pull request | Run pre-commit, unit tests, transformations and data checks against clean fixtures. Run the [infrastructure tests](../tests/test_cdk.py) and `cdk synth --no-lookups` for dev and demo. Require passing checks before merge. Keep deployment credentials unavailable to pull request code. |
| Trusted change review | Use `cdk diff` against the target stack to review resource replacements, lake retention and IAM changes before merge. |
| Merge to the default branch | Recheck the merged commit, package its Lambda and Glue assets and run `cdk deploy` for dev. Record the commit, stack and deployment outcome. Keep demo deployments separate. |

Use GitHub OIDC to obtain temporary AWS credentials. Restrict the deployment role to the designated repository and deployment environment. Keep the review role separate from the deployment role and from runtime pipeline roles. Supply `BudgetEmail` through an environment secret.

### Existing stack and recovery

The [SAM template](../template.yaml) remains the source of truth for the live `fish-market-bronze` stack. Validate CDK in an isolated environment first. Before transferring ownership, review each resource and preserve the existing lake bucket, data and Iceberg metadata. Each resource should have one managing stack.

If deployment fails, inspect CloudFormation events and verify rollback before retrying. Redeploy the last known good revision when needed. Stack rollback does not restore data written by pipeline jobs. Follow the [CDK platform guide](cdk-platform.md) for setup, verification and deployment.

## Decision 012 — Remote stack state and concurrent deployments

**Accepted 27 December 2026 · Module 8**

Use CloudFormation as the remote state manager for the [AWS CDK platform](cdk-platform.md#remote-state-and-concurrent-deployments). Stack identity combines AWS account, Region and stack name. Each environment has its own stack. The CDK bootstrap bucket holds deployment assets. The lake bucket holds business data. Neither needs a second copy of stack state.

CloudFormation controls conflicting operations on the same stack. A second incompatible update can fail while the first runs. This protection covers the stack operation only. It does not queue CI jobs, coordinate separate stacks or lock their shared inputs. The [deployment wrapper](../scripts/cdk.sh) blocks hotswap and watch modes to keep changes under CloudFormation control. The dev deployment uses a concurrency group for the London stack with cancellation of active deployments disabled.

Keep CDK source, configuration and dependency pins in Git. Exclude generated assemblies, staged assets, local context, deployment outputs, DuckDB files, lake backups and any Terraform state. Run the [repository checks](../tests/test_infra_state.py) to verify the exclusions. Local synthesis can be repeated from the source tree. Deleting local output does not remove deployed resources.

See [AWS CDK deployment](https://docs.aws.amazon.com/cdk/v2/guide/deploy.html), [CDK assets](https://docs.aws.amazon.com/cdk/v2/guide/assets.html) and [CloudFormation stack events](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/view-stack-events.html).
