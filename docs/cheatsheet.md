# Cheatsheet: commands, starter code and links

A one-page companion to the modules. Copy what helps, change what doesn't. The starter code is deliberately small: it shows a pattern, not the answer, so you still have the interesting decisions to make.

Contents: [your repository](#your-repository) · [repo scripts](#repo-scripts) · [local tools](#local-tools-and-containers) · [starter code](#starter-code) · [cloud CLIs](#cloud-clis) · [Data Factory tips](#azure-data-factory-and-the-local-mock-api) · [documentation](#documentation)

---

## Your repository

Work in **your own copy** of the starter repo, in your personal GitHub account. Never push to the Solirius starter repo: your GitHub Actions, secrets and cloud credentials belong in your repository, not in the Solirius organisation.

```bash
# On https://github.com/Solirius/fish-market-woc: "Use this template" > "Create a new repository",
# owner = your own account. Then:
git clone https://github.com/<your-username>/fish-market-woc.git
cd fish-market-woc

# Small branches, merged into your main with a pull request
git switch -c feat/ingest-reviews
git add -p                                  # review each change before staging it
git commit -m "feat: land API reviews in bronze"
git push -u origin feat/ingest-reviews
gh pr create --fill                         # GitHub CLI, or open the PR in the browser
```

- Add your buddy (and a trainer if you want a review) as collaborators: **Settings > Collaborators**.
- Repository secrets for GitHub Actions: **Settings > Secrets and variables > Actions**.
- Forked instead of using the template? Turn Actions on in the **Actions** tab: workflows are disabled on new forks.

## Repo scripts

```bash
python3 scripts/mock_api.py                        # REST API on http://localhost:8000 (curl / lists endpoints)
python3 scripts/mock_api.py --port 9000            # another port
python3 scripts/replay_stream.py --limit 5         # print 5 order events
python3 scripts/replay_stream.py --speed 0         # everything at once, no waiting
python3 scripts/replay_stream.py --late-rate 0.05 --duplicate-rate 0.02 --seed 1
python3 scripts/generate_data.py --orders 500000   # big dataset for Spark (module 11)
python3 scripts/generate_data.py --chaos           # new problems to test your checks (module 9)
git checkout data/                                 # back to the committed data
```

## Local tools and containers

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt

brew install colima docker && colima start --cpu 4 --memory 8

# Local only: these passwords never leave your laptop. Use a secret store in the cloud.
docker run -d --name minio -p 9000:9000 -p 9001:9001 \
  -e MINIO_ROOT_USER=minio -e MINIO_ROOT_PASSWORD=minio-local-only \
  quay.io/minio/minio server /data --console-address ":9001"      # console on http://localhost:9001
docker run -d --name pg -p 5432:5432 -e POSTGRES_PASSWORD=postgres-local-only postgres:16
docker run -d --name redpanda -p 9092:9092 redpandadata/redpanda:latest \
  redpanda start --mode dev-container --kafka-addr 0.0.0.0:9092 --advertise-kafka-addr localhost:9092

# Stream the order events into a topic (module 10)
docker exec redpanda rpk topic create orders
python3 scripts/replay_stream.py | docker exec -i redpanda rpk topic produce orders

docker ps                      # what is running
docker rm -f minio pg redpanda # stop and remove
```

The mock API uses port 8000 by default and MinIO uses 9000, so use `--port` if you move either.

## Starter code

### API to bronze, with retries and pagination (module 4)

The API fails about 5% of the time with HTTP 503, and `/reviews` is paginated through `next_page`.

```python
import datetime as dt
import json
from pathlib import Path

import requests
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

BASE_URL = "http://localhost:8000"


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, requests.HTTPError):
        return exc.response is not None and exc.response.status_code >= 500
    return isinstance(exc, (requests.ConnectionError, requests.Timeout))


@retry(retry=retry_if_exception(_retryable), stop=stop_after_attempt(5),
       wait=wait_exponential(multiplier=0.5, max=8), reraise=True)
def get_json(path: str, **params) -> dict:
    response = requests.get(f"{BASE_URL}{path}", params=params, timeout=10)
    response.raise_for_status()
    return response.json()


def land_reviews(lake: Path = Path("lake"), since: str | None = None) -> int:
    """Copy every page of /reviews into bronze exactly as received."""
    run_at = dt.datetime.now().strftime("%Y-%m-%dT%H%M%S")
    folder = lake / "bronze" / "reviews" / f"ingested_at={run_at}"
    folder.mkdir(parents=True, exist_ok=True)
    page, rows = 1, 0
    while page:
        params = {"page": page, "page_size": 500} | ({"since": since} if since else {})
        body = get_json("/reviews", **params)
        (folder / f"page_{page:04}.json").write_text(json.dumps(body["data"]))
        rows += len(body["data"])
        page = body["next_page"]
    return rows


if __name__ == "__main__":
    print(land_reviews(), "reviews landed")
```

For incremental loads, store the latest `posted_at` you landed (a watermark) and pass it as `since` next time.

### Raw CSV to bronze and silver with DuckDB (modules 4 to 6)

Bronze keeps the data as received, so read every column as text. Silver is where you fix types.

```python
from pathlib import Path

import duckdb

Path("lake/silver").mkdir(parents=True, exist_ok=True)
con = duckdb.connect("lake/fish.duckdb")

con.sql("""
    CREATE OR REPLACE TABLE bronze_sales AS
    SELECT *, current_timestamp AS _ingested_at, 'fish_market_sales.csv' AS _source_file
    FROM read_csv('data/raw/fish_market_sales.csv', all_varchar = true, header = true)
""")

con.sql("""
    CREATE OR REPLACE TABLE silver_sales AS
    SELECT
        "Order ID" AS order_id,
        coalesce(
            try_strptime("Order Date", '%Y-%m-%d %H:%M'),
            try_strptime("Order Date", '%d/%m/%Y')          -- add the other formats you find
        ) AS order_ts,
        try_cast(replace("Unit Price", '£', '') AS DECIMAL(10, 2)) AS unit_price,
        lower(trim("Sales Channel")) AS channel_raw,       -- then map it to Walk-in, Online, Phone
        *
    FROM bronze_sales
""")

# Rows you could not parse go to quarantine, not to the bin
con.sql("CREATE OR REPLACE TABLE quarantine_sales AS SELECT * FROM silver_sales WHERE order_ts IS NULL")

# Write a layer out as Parquet, partitioned by year
con.sql("""
    COPY (SELECT *, year(order_ts) AS order_year FROM silver_sales WHERE order_ts IS NOT NULL)
    TO 'lake/silver/sales' (FORMAT parquet, PARTITION_BY (order_year), OVERWRITE_OR_IGNORE)
""")
```

Removing rows pasted twice: keep one row per natural key with `QUALIFY`.

```sql
SELECT *
FROM bronze_sales
QUALIFY row_number() OVER (
    PARTITION BY "Order ID", "Fish", "Quantity", "Unit Price"   -- decide what makes a row unique
    ORDER BY _ingested_at
) = 1;
```

Delta Lake instead of plain Parquet (module 5):

```python
from deltalake import DeltaTable, write_deltalake

df = con.sql("SELECT * FROM silver_sales WHERE order_ts IS NOT NULL").arrow()
write_deltalake("lake/silver/sales_delta", df, mode="overwrite")
print(DeltaTable("lake/silver/sales_delta").history()[:1])       # time travel starts here
```

### A data test with pytest (modules 6 and 9)

A test passes when the "bad rows" query returns nothing.

```python
# tests/test_silver_sales.py
import duckdb
import pytest


@pytest.fixture(scope="module")
def con():
    return duckdb.connect("lake/fish.duckdb", read_only=True)


def test_every_row_has_a_valid_date_or_is_quarantined(con):
    bad = con.sql("SELECT count(*) FROM silver_sales WHERE order_ts IS NULL").fetchone()[0]
    quarantined = con.sql("SELECT count(*) FROM quarantine_sales").fetchone()[0]
    assert bad == quarantined


def test_prices_are_positive(con):
    assert con.sql("SELECT count(*) FROM silver_sales WHERE unit_price <= 0").fetchone()[0] == 0
```

### dbt with DuckDB (module 6)

```bash
pip install dbt-duckdb
dbt init fish_market          # creates the project; answer duckdb
dbt build                     # runs models and tests together
dbt docs generate && dbt docs serve
```

`~/.dbt/profiles.yml`:

```yaml
fish_market:
  target: dev
  outputs:
    dev:
      type: duckdb
      path: ../lake/fish.duckdb
      threads: 4
```

`models/sources.yml`, reading the raw CSV straight from the repo:

```yaml
sources:
  - name: raw
    meta:
      external_location: "read_csv('../data/raw/{name}.csv', all_varchar = true)"
    tables:
      - name: fish_market_sales

models:
  - name: stg_sales
    columns:
      - name: order_id
        data_tests: [not_null]
      - name: channel
        data_tests:
          - accepted_values:
              arguments:
                values: ['Walk-in', 'Online', 'Phone']
```

### Orchestration (module 7)

```bash
pip install dagster dagster-webserver
PYTHONPATH=. dagster dev -f pipeline.py                                # UI on http://localhost:3000
# or
pip install apache-airflow && airflow standalone                        # UI on http://localhost:8080
```

A minimal Dagster pipeline with retries and a daily schedule:

```python
# pipeline.py
from dagster import (Definitions, RetryPolicy, ScheduleDefinition, asset,
                     define_asset_job)


@asset(retry_policy=RetryPolicy(max_retries=3, delay=10))
def bronze_reviews() -> None:
    from ingest_reviews import land_reviews     # your code from module 4, in ingest_reviews.py
    land_reviews()


@asset(deps=[bronze_reviews])
def silver_reviews() -> None:
    ...                                          # your transformation


daily = define_asset_job("daily", selection="*")
defs = Definitions(assets=[bronze_reviews, silver_reviews],
                   schedules=[ScheduleDefinition(job=daily, cron_schedule="0 6 * * *")])
```

## Cloud CLIs

Create the budget alert first (module 1). Put everything in one resource group or under one tag so you can delete it in one go.

```bash
# Azure
az login
az group create --name woc-<your-name> --location uksouth
az storage account create --name woc<yourname>lake --resource-group woc-<your-name> \
  --sku Standard_LRS --kind StorageV2 --hierarchical-namespace true            # ADLS Gen2
az group delete --name woc-<your-name> --yes                                  # tear everything down

# AWS
aws configure sso                       # or aws configure
aws s3 mb s3://woc-<your-name>-lake --region eu-west-2
aws s3 rb s3://woc-<your-name>-lake --force                                   # empty and delete
```

## Azure Data Factory and the local mock API

Data Factory runs in Azure, so it cannot reach `localhost` on your laptop. Pick one:

1. **Tunnel (quickest):** `cloudflared tunnel --url http://localhost:8000` (or `ngrok http 8000`) gives you a public HTTPS URL. Use it as the base URL of the REST linked service with the default Azure integration runtime. The URL changes each time, so make it a linked service parameter, and stop the tunnel when you finish.
2. **Self-hosted integration runtime:** install it on the machine running the API and use `http://localhost:8000`. Windows only.
3. **Host the API in Azure:** run `mock_api.py` in a container on Azure Container Apps with scale to zero. Good practice for module 8.

In the Copy activity: pagination rule `QueryParameters.page` = `$.next_page`, collection reference `$.data`, and a retry of 3 at 30 seconds for the deliberate 503s.

## Documentation

| Topic | Links |
|---|---|
| Python | [Requests](https://requests.readthedocs.io/) · [Tenacity](https://tenacity.readthedocs.io/) · [pandas](https://pandas.pydata.org/docs/) · [Polars](https://docs.pola.rs/) · [pytest](https://docs.pytest.org/) |
| Storage and formats | [DuckDB](https://duckdb.org/docs/) · [Delta Lake (delta-rs)](https://delta-io.github.io/delta-rs/) · [PyIceberg](https://py.iceberg.apache.org/) · [MinIO](https://min.io/docs/minio/container/index.html) · [PostgreSQL](https://www.postgresql.org/docs/) |
| Transformation | [dbt](https://docs.getdbt.com/) · [dbt-duckdb](https://github.com/duckdb/dbt-duckdb) · [PySpark](https://spark.apache.org/docs/latest/api/python/) |
| Orchestration | [Dagster](https://docs.dagster.io/) · [Airflow](https://airflow.apache.org/docs/) · [Prefect](https://docs.prefect.io/) |
| Streaming | [Redpanda](https://docs.redpanda.com/) · [Apache Kafka](https://kafka.apache.org/documentation/) |
| Azure | [Data Factory REST connector](https://learn.microsoft.com/azure/data-factory/connector-rest) · [Azure Databricks](https://learn.microsoft.com/azure/databricks/) · [Bicep](https://learn.microsoft.com/azure/azure-resource-manager/bicep/) · [Power BI](https://learn.microsoft.com/power-bi/) |
| AWS | [Glue](https://docs.aws.amazon.com/glue/) · [Athena](https://docs.aws.amazon.com/athena/) · [CDK](https://docs.aws.amazon.com/cdk/) |
| IaC and CI/CD | [Terraform](https://developer.hashicorp.com/terraform/docs) · [GitHub Actions](https://docs.github.com/actions) · [pre-commit](https://pre-commit.com/) |
| Quality | [Great Expectations](https://docs.greatexpectations.io/) · [Soda](https://docs.soda.io/) · [OpenLineage](https://openlineage.io/docs/) |
| Containers | [Colima](https://github.com/abiosoft/colima) · [Docker CLI](https://docs.docker.com/reference/cli/docker/) |

Each module's own Resources section has more, and Google Classroom has the quizzes.
