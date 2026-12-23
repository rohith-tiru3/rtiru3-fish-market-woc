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

## Storage and isolation

Each job has its own execution role. Only one workflow run can be active at a time. AWS supplies the [workflow run ID](https://docs.aws.amazon.com/glue/latest/dg/workflow-run-properties-code.html) used in the S3 keys.

- `silver/sales/workflow/<run-id>/` contains the restricted sales database, deduplicated review snapshot and reference files.
- `gold/workflow/<run-id>/market.duckdb` contains the gold stars and reporting views.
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
