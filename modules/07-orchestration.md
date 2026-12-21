# Module 7: Orchestration

**Compulsory** · about 3 hours · after modules 4 and 6

## Why this matters

A pipeline that only runs when you type the commands in the right order is a script, not a platform. The fish market needs its numbers refreshed every morning without anyone touching anything, and it needs to know when something breaks.

## You will learn to

- express a pipeline as a graph of tasks with dependencies
- schedule it, retry failures and alert on them
- parameterise runs by date and backfill past dates
- keep every task idempotent so reruns are safe

## Tasks

1. **Pick your orchestrator.** Airflow, Dagster, Prefect, or your cloud's service. Write decision record.
2. **Build one pipeline** with this shape:
   ```
   ingest_files ─┐
                 ├─▶ bronze_to_silver ─▶ silver_to_gold ─▶ run_tests ─▶ publish_report
   ingest_api  ──┘
   ```
   File and API ingestion run in parallel.
3. **Schedule** it daily at 06:00 UK time.
4. **Retries.** Give the API task retries with a delay. Prove it: start the mock API with a high failure rate (`python3 scripts/mock_api.py --failure-rate 0.3`) and show a task that failed, retried and succeeded. If your ingestion code already retries each HTTP call (module 4), lower its attempts for this demo, or the task will never fail.
5. **Parameterise by date.** Pass the logical run date to your tasks (for example, to set the reviews watermark or the ingest partition). The data covers 2024 and 2025, so map the run date into that range, or start the API with `--as-of` to simulate a given day.
6. **Backfill.** Run the pipeline for a range of past dates and show that the result is the same as one normal run (idempotency).
7. **Alerting.** On failure, send a notification: email, a Google Chat webhook, or at least a clearly logged failure state you can show.
8. **Run report.** The last task stores a small summary: row counts per layer, tests passed and failed, duration.

| | Azure | AWS | Local |
|---|---|---|---|
| Options | Data Factory pipelines, Databricks Workflows, or Airflow or Dagster on a VM | MWAA, Step Functions, Glue workflows | `airflow standalone`, or `dagster dev`, in Docker or a virtual environment |

## Done when

- [ ] One trigger runs the whole pipeline from raw files to tested gold
- [ ] It is scheduled daily
- [ ] A retry is visible in the logs or UI
- [ ] A backfill has run and produced no duplicates
- [ ] A failure produces an alert or a clearly visible failed state
- [ ] Decision record for your orchestrator

## Stretch

- Make the gold step depend on data, not time: only run when new bronze data has landed (Airflow datasets or assets, Dagster sensors).
- Add a manual approval step before publishing.

## Submit in Google Classroom

A screenshot of a successful run graph, and one of a run with a retry.

## Resources

- Apache Airflow: <https://airflow.apache.org/docs/apache-airflow/stable/index.html>
- Dagster: <https://docs.dagster.io/>
- Prefect: <https://docs.prefect.io/>
- Azure Data Factory: <https://learn.microsoft.com/azure/data-factory/introduction>
- Amazon MWAA: <https://docs.aws.amazon.com/mwaa/latest/userguide/what-is-mwaa.html>
