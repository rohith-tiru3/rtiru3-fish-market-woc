# Glue backfill and idempotency

The London workflow `fish-market-bronze-pipeline` replayed 5–7 July 2024, spanning the carp price change on 6 July. The comparison uses a normal run without a logical date override and the same source data.

## Results

All three backfills matched the normal run when verified on 24 December 2026.

| Run | Sales lines | Reviews | Net sales | Missing rows | Extra rows |
| --- | ---: | ---: | ---: | ---: | ---: |
| Normal baseline | 16,901 | 1,800 | £725,115.99 | — | — |
| 2024-07-05 | 16,901 | 1,800 | £725,115.99 | 0 | 0 |
| 2024-07-06 | 16,901 | 1,800 | £725,115.99 | 0 | 0 |
| 2024-07-07 | 16,901 | 1,800 | £725,115.99 | 0 | 0 |

Each replay preserved 101 duplicate records and 3 rejected rows in silver. No new bronze records were loaded. All 24 bronze objects and both ingestion manifests remained unchanged. The review watermark stayed at `2025-12-31T19:25:00`.

The [verification record](backfill-verification.json) includes the full Glue run IDs and per-table differences. Each pair gives the number of missing and extra rows, in that order.

## What the comparison proves

Each logical date labels a full snapshot. Read one published snapshot at a time. Combining the three partitions would count the same orders three times. This test covers replay with unchanged inputs. It does not reconstruct what was known on each historical day.

- All six Glue actions must succeed and the published report must show that gold passed its tests. Each dated stage must carry the requested date.
- The verifier compares schemas and uses DuckDB `EXCEPT ALL` in both directions across all seven gold tables and the four silver tables for sales, duplicates, rejections and fish aliases. This catches changes in duplicate counts even when totals match. Only the audit timestamp `sales_rejected.rejected_at` is excluded.
- Silver reviews are compared as sorted JSON records, retaining repeated records. Gold quality checks run again locally.
- Before and after each replay the verifier checks S3 keys and ETags for bronze and the ingestion manifests, plus the complete review watermark. Both ingestion jobs must report zero new records.

## Run another comparison

From the repository root, use a Python environment with boto3 and DuckDB compatible with the Glue snapshots (tested with DuckDB 1.4.3). Choose a successful normal run whose S3 artifacts and Glue history are still available. The following command starts billable jobs for missing dates in the inclusive range.

```bash
python -m scripts.backfill_glue \
  --profile rtiru-solirius --region eu-west-2 --stack fish-market-bronze \
  --baseline wr_ca98a84eb9d2649bc6b52400e03292a9d63d22cc0dc290d92d5e593c02cf0956 \
  --start 2024-07-05 --end 2024-07-07 \
  --directory output/backfill --execute
```

The [runner](../scripts/backfill_glue.py) processes one date at a time. File and API ingestion still run in parallel within each workflow. It saves the initial inventory, a run ID per date, each published report and a final `verification.json` locally. Keep these files together.

Repeat the command with the same directory to resume. Omit `--execute` to verify saved IDs without starting jobs. Use a fresh directory for a new experiment. If a start request times out before an ID is saved, check Glue history first. Save any confirmed run ID in the file named for its date (for example `output/backfill/2024-07-06`) before resuming.
