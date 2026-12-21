# Module 4: Batch Ingestion

**Compulsory** · about 3 hours

## Why this matters

Ingestion is where most pipelines quietly lose data or duplicate it. Your job here is not to clean anything: it is to land every source in bronze **exactly as received**, reliably, repeatably and traceably, so that nothing downstream ever has to go back to the source.

## You will learn to

- land files and API data into a bronze layer without changing them
- add load metadata so every row can be traced to its source
- call a flaky, paginated API with retries and backoff
- load incrementally with a watermark
- make a load idempotent: running it twice gives the same result

## Tasks

1. **Bronze layout.** Decide where bronze lives and how it's organised, for example `bronze/<source>/ingest_date=YYYY-MM-DD/`. Write it down.
2. **Land the files.** Copy `fish_market_sales.csv`, `stores.csv`, `fish_catalogue.json` and `price_list.json` into bronze as they are. Add load metadata alongside: source file name, file checksum, ingestion timestamp, batch ID.
3. **Ingest from the API.** Start `python3 scripts/mock_api.py`, then pull `/fish`, `/prices` and `/reviews` into bronze.
   - `/reviews` is paginated: follow `next_page` until it is `null`.
   - The API fails with HTTP 503 about 5% of the time on purpose. Add retries with exponential backoff and a maximum number of attempts. Log every retry.
4. **Incremental reviews.** Store a watermark (the latest `posted_at` you have loaded) and on the next run call `/reviews?since=<watermark>`. Where does the watermark live, and what happens if a run fails halfway?
   - The data is static, so to see new reviews arrive, move the API's clock forward: run once with `python3 scripts/mock_api.py --as-of 2025-06-30`, then restart it with `--as-of 2025-12-31` and run again. Only the second half of the reviews should load.
5. **Idempotency.** Run the whole ingestion twice. Bronze must not contain duplicates. Options: overwrite the partition for the batch, skip files whose checksum you've already loaded, or merge on a key.
6. **A small run report.** At the end of each run, print or store: rows or records per source, retries, duration, batch ID.

| | Azure | AWS | Local |
|---|---|---|---|
| Typical tools | Data Factory copy activity and REST connector, or Python in Databricks | Glue Python shell or a Lambda, or Python on EC2 | Python with `requests` and `httpx`, `dlt`, or Airbyte in Docker |

## Done when

- [ ] Every file and API endpoint lands in bronze, unchanged, with load metadata
- [ ] Pagination works and every review is loaded once
- [ ] Retries handle the deliberate 503s (shown in your logs)
- [ ] A second run loads only new reviews, using the watermark
- [ ] Running ingestion twice creates no duplicates
- [ ] Decision record for your bronze layout and tool choice

## Stretch

- Use `dlt` or Airbyte instead of hand-written code and compare the effort.
- Simulate a schema change: add a column to a copy of the CSV and show what your ingestion does.

## Submit in Google Classroom

Link to your ingestion PR and a run report from two consecutive runs.

## Resources

- Data Factory REST connector: <https://learn.microsoft.com/azure/data-factory/connector-rest>
- AWS Glue Python shell jobs: <https://docs.aws.amazon.com/glue/latest/dg/add-job-python.html>
- dlt (data load tool): <https://dlthub.com/docs/intro>
- Airbyte: <https://docs.airbyte.com/>
- Python `tenacity` for retries: <https://tenacity.readthedocs.io/>
