# Fish market Glue workflow

The [SAM template](../template.yaml) defines one on-demand AWS Glue workflow. A single start trigger launches both ingestion jobs. All downstream triggers require success in the same workflow run.

```mermaid
flowchart LR
    A[ingest_files] --> C[bronze_to_silver]
    B[ingest_api] --> C
    C --> D[silver_to_gold]
    D --> E[run_tests]
    E --> F[publish_report]
```

| Job | Work and success criteria |
|---|---|
| `ingest_files` | Invoke the file Lambda synchronously. Accept SUCCESS or NO_CHANGE. |
| `ingest_api` | Invoke the API Lambda synchronously. The existing loader handles pagination, retries and review watermarks. Accept SUCCESS or NO_CHANGE. |
| `bronze_to_silver` | After both loaders succeed, read committed manifests, verify the latest four files and review pages, run the sales contract and reconcile accepted, rejected and duplicate rows. |
| `silver_to_gold` | Read this run's silver snapshot and reference files, build the local DuckDB stars and views, then upload the candidate database and record its SHA-256. |
| `run_tests` | Download the candidate, verify the checksum, run the [gold checks](../src/quality/gold.py) and reconcile both fact counts to silver. |
| `publish_report` | Publish one JSON report with the tested gold key and checksum, ingestion results, layer counts, validation status, net sales and elapsed time from first loader start. |

## Deploy

Use the [SAM prerequisites](aws-bronze.md) and an account authorised to manage Glue workflows, triggers, jobs and their IAM roles. The [deployment helper](../scripts/deploy_aws_bronze.sh) packages the [job entry point](../src/orchestration/glue_job.py) with the transformation code and uploads it to the lake. Finish the upload before starting a run. Avoid deploying during a run.

```bash
export AWS_PROFILE=rtiru-solirius AWS_DEFAULT_REGION=eu-west-2
export PATH="$HOME/.local/bin:$PATH"
bash scripts/deploy_aws_bronze.sh
```

For a fresh training bucket, seed the incoming fixtures once using the [ingestion guide](aws-bronze.md). An existing seeded stack needs no additional seed.

## Start one run and inspect it

```bash
stack=fish-market-bronze
workflow="$stack-pipeline"
bucket=$(aws cloudformation describe-stacks --stack-name "$stack" \
  --query "Stacks[0].Outputs[?OutputKey=='LakeBucket'].OutputValue | [0]" --output text)
run=$(aws glue start-workflow-run --name "$workflow" --query RunId --output text)
echo "$run"
```

Check progress using the same shell variables. Wait for six successful actions before reading the report.

```bash
aws glue get-workflow-run --name "$workflow" --run-id "$run" \
  --include-graph --query 'Run.{State:Status,Jobs:Statistics}'
aws s3 cp "s3://$bucket/_metadata/run_reports/workflow/$run.json" -
```

Use the report as the publication signal. A run may have written intermediate files even when a later job failed. Inspect the failed job in Glue and its CloudWatch logs. Start the workflow again after the issue is resolved. The loaders skip unchanged inputs and the new run reads previous committed review pages.

## Logical run date

See [Backfill and idempotency](backfill.md) for the range command and verified results.

Pass `logical_date` as a Glue workflow run property in strict `YYYY-MM-DD` format. All six jobs read the same workflow run. An explicit date is used exactly as supplied. If omitted, the workflow start time in Europe/London determines the month and day. Even years map to 2024 and odd years to 2025 for the training fixtures. This keeps 29 February valid and prevents jobs crossing midnight from changing the date.

```bash
aws glue start-workflow-run --profile rtiru-solirius --region eu-west-2 \
  --name fish-market-bronze-pipeline \
  --run-properties '{"logical_date":"2024-07-06"}'
```

The logical date determines partitions and labels the run. It does not filter the sales snapshot or impose a review cutoff. Each loader receives the date in its Lambda event. New bronze files and manifests use `ingest_date=YYYY-MM-DD`. Unchanged source bytes stay in their original partition. Direct Lambda invocations without a logical date retain the UTC ingestion-date default.

Each stage records `logical_date` and keeps real execution timestamps separately. Downstream jobs reject inconsistent stage dates. The S3 report key still uses the workflow run ID, so historical reports remain readable with the exporter. The review watermark advances only from committed review timestamps. A replay with an earlier logical date cannot rewind it.

### Dated run verification

On 24 December 2026 the London workflow completed all six stages for logical date `2024-07-06`. Both ingestion jobs returned `NO_CHANGE`. The review watermark remained `2025-12-31T19:25:00`. The report confirmed 16,901 sales lines, 1,800 reviews and £725,115.99 in net sales. The logical date was present in every stage result and the published report.

Run ID `wr_1e9e144897c0ceaec23ff734bd614c67f190f2a82959094594c9002decf8ae57`.

## Storage and isolation

Each job has its own execution role. Only one workflow run can be active at a time. AWS supplies the [workflow run ID](https://docs.aws.amazon.com/glue/latest/dg/workflow-run-properties-code.html) used in the S3 keys.

- `silver/sales/workflow/logical_date=YYYY-MM-DD/<run-id>/` contains the restricted sales database, deduplicated review snapshot and reference files.
- `gold/workflow/logical_date=YYYY-MM-DD/<run-id>/market.duckdb` contains the gold stars and reporting views.
- `_metadata/workflow/<run-id>/` contains stage results.
- `_metadata/run_reports/workflow/<run-id>.json` identifies the validated gold snapshot.

The jobs process the training data on local temporary disk. The separate Iceberg price-history exercise remains independent. Use the reference price list for sales reconciliation. Each run retains a separate snapshot, so select one validated run for reporting.

## Local verification

```bash
.venv/bin/python -m pip install -r requirements.txt -r requirements-aws-test.txt
.venv/bin/python -m unittest tests.test_glue tests.test_aws_bronze
```

The graph test checks the fan-out and every success dependency. The offline integration test uses mocked S3 and the actual Lambda handlers, runs both ingestion branches concurrently and repeats the six stages with unchanged inputs.

## Verified London run

On 23 December 2026, `fish-market-bronze-pipeline` completed all six jobs in `eu-west-2` with no failures or timeouts. Glue started the two ingestion jobs 102 milliseconds apart.

| Job | Started UTC | Finished UTC |
|---|---|---|
| ingest_files | 18:38:52.853 | 18:39:19.012 |
| ingest_api | 18:38:52.955 | 18:39:19.647 |
| bronze_to_silver | 18:39:51.173 | 18:40:36.958 |
| silver_to_gold | 18:41:08.651 | 18:41:53.761 |
| run_tests | 18:42:24.850 | 18:42:49.896 |
| publish_report | 18:43:20.360 | 18:43:42.441 |

File ingestion returned `NO_CHANGE` and API ingestion returned `NO_CHANGE`. The existing bronze snapshot yielded 16,901 accepted lines, 101 duplicate copies and 3 rejected records from 17,005 sales lines. The published database contains 1,800 reviews and £725,115.99 net sales.

Run ID `wr_ca98a84eb9d2649bc6b52400e03292a9d63d22cc0dc290d92d5e593c02cf0956`. To read this report with the environment variables above, set `run` to this ID and use the S3 command in the inspection section.

## API task retries

Only `ingest_api` has `MaxRetries: 2`. Glue can start up to three job attempts in total. The [job](../src/orchestration/glue_job.py) stores `api_attempt` in the workflow run properties. Each retry waits an additional 15 seconds before invoking the entire API loader. Glue scheduling and worker startup add time. A Lambda function error fails the job even when the invocation itself returned HTTP 200.

The loader separately retries a transient HTTP failure up to four times after the first request, waiting 1, 2, 4 and 8 seconds. A failed fetch does not commit pending pages or advance the review watermark. The final report distinguishes `ingest_api.task_retries` (Glue retries) from `ingest_api.retries` (HTTP retries during the successful Lambda invocation).

### Reproduce a task failure

For the private training mock only, run the following with the profile and region from the deployment section. This starts a billable workflow. Ordinary workflow runs omit the demo property.

```bash
workflow=fish-market-bronze-pipeline
run=$(aws glue start-workflow-run --name "$workflow" \
  --run-properties '{"retry_demo":"true"}' --query RunId --output text)
echo "$run"
```

The first invocation requests a deliberate HTTP 503 on every fetch from the private mock. The retry drops that request flag. The normal 5% random failure rate stays enabled throughout. The demo does not change a global setting or send the flag to an external API.

Inspect the job attempts in **AWS Glue → ETL jobs → fish-market-bronze-ingest_api → Runs**, or run this command.

```bash
aws glue get-workflow-run --name "$workflow" --run-id "$run" --include-graph \
  --query "Run.Graph.Nodes[?Name=='fish-market-bronze-ingest_api'].JobDetails.JobRuns[].{Attempt:Attempt,State:JobRunState,Start:StartedOn,End:CompletedOn,Error:ErrorMessage}" \
  --output table
```

During the demonstration, the workflow briefly showed `COMPLETED` between actions. Confirm six successful actions and the final S3 report before treating the pipeline as finished. Glue numbers the first attempt zero.

### Live retry evidence, 23 December 2026

Workflow run `wr_8710e74964bdaa5b0a8b0ae1daa387c00292df5b8e80aceeba9821249d71253f` in London.

| Glue attempt | Started UTC | Finished UTC | Result |
|---|---|---|---|
| 0 | 19:03:11.544 | 19:03:51.134 | FAILED — HTTP 503 |
| 1 | 19:04:22.815 | 19:04:55.671 | SUCCEEDED — NO_CHANGE |

The retry started 31.681 seconds after the failed attempt ended. CloudWatch recorded the following messages 15.015 seconds apart in `/aws-glue/python-jobs/output`, stream `jr_d4fef0e8ca88902dc4812c78de40026485605ec0898033711d880c471d91a4d5_attempt_1`.

```text
ingest_api retry 1: waiting 15s
ingest_api attempt 2, retry_demo=False
```

The successful invocation read 10 fish and 19 price periods. The watermark was already current, so no reviews were due. The API report recorded two task attempts and one retry. File ingestion ran once. Silver started at 19:05:27 UTC after both ingestion jobs succeeded.

All six actions finished successfully. The published report confirmed 16,901 sales lines, 1,800 reviews, £725,115.99 in net sales and a passing gold validation.

## Export a completed run

The [exporter](../scripts/export_glue_run.py) reads the stack outputs, Glue attempt history and published S3 report. It requires the packages in `requirements.txt`. Run it from the repository root with the workflow run ID beginning with `wr_`.

```bash
.venv/bin/python scripts/export_glue_run.py \
  wr_8710e74964bdaa5b0a8b0ae1daa387c00292df5b8e80aceeba9821249d71253f \
  --profile rtiru-solirius
```

The command writes Excel and Markdown files under `output/`, which Git ignores. Use `--output` to select a different directory. The Excel workbook contains Summary, Job attempts, Ingestion, Row counts and Evidence sheets. The export numbers attempts from 1 for readability. It includes the error message from failed attempts, so review the report before sharing.

## Failure alerts

All six stages use the same [Glue entry point](../src/orchestration/glue_job.py). After argument parsing, an exception during date lookup or stage execution writes one JSON alert to standard error and re-raises the exception. A missing logical date means date lookup failed. The alert omits exception messages and payloads. Treat the separate traceback as restricted.

An alert identifies a failed **attempt**. Check the workflow run ID in Glue for retries and final status before restarting a job. A worker killed by a timeout or a startup failure can bypass the Python handler. Check Glue job history for those failures.

### Local demonstration

Run the [packaged job test](../tests/test_glue_alert.py) from the repository root. It simulates a Lambda failure with HTTP 503, checks that the exception propagates and prints the captured alert. No live jobs are started.

```bash
python -m unittest tests.test_glue_alert.AlertTests.test_failed_attempt
```

Captured output from the local demonstration, formatted for readability

```json
{
  "event": "glue_task_failed",
  "severity": "ERROR",
  "status": "FAILED",
  "timestamp": "2026-12-24T10:39:54.299945+00:00",
  "workflow": "demo",
  "workflow_run_id": "wr_demo",
  "stage": "ingest_api",
  "logical_date": "2024-07-06",
  "error_type": "RuntimeError"
}
```

### Find alerts in London

After deploying the updated Glue script, search the Python shell error logs in CloudWatch. Use the workflow run ID to correlate the alert with the job history. A failed workflow may never reach `publish_report`.

```bash
aws logs tail /aws-glue/python-jobs/error \
  --profile rtiru-solirius --region eu-west-2 --since 24h \
  --filter-pattern '"glue_task_failed"'
```

## Run summary

The final task, `publish_report`, saves a compact `summary` inside the existing S3 report at `_metadata/run_reports/workflow/<workflow-run-id>.json`. The [example summary](run-summary-example.json) comes from a local integration run with simulated AWS services. The Excel and Markdown exporter reads this section when present.

- **Bronze** counts sales lines and committed review records before deduplication. Replays can read the entire snapshot while loading zero new rows. Reference files and API lookup counts remain in the ingestion details.
- **Silver** separates accepted sales, duplicates, rejected lines and deduplicated reviews.
- **Gold** lists the five dimensions and two facts separately. Adding their counts would mix different business entities.
- **Tests** counts seven combined key checks, eight relationships, valid channels, line totals and two silver-to-gold count comparisons. The checksum is a prerequisite.
- **Duration** measures seconds from the earliest recorded loader start to report creation, including the time between stages.

If a data check fails, `run_tests` writes the pass and failure counts and reasons to `_metadata/workflow/<workflow-run-id>/run_tests.json` before raising an error. Glue skips publication. Earlier execution failures may have no test results. Use the failure logs in that case.

To read the summary, set `LAKE_BUCKET` and `RUN_ID` to the bucket name and workflow run ID.

```bash
aws s3 cp "s3://${LAKE_BUCKET}/_metadata/run_reports/workflow/${RUN_ID}.json" - \
  --profile rtiru-solirius --region eu-west-2 | jq '.summary'
```
