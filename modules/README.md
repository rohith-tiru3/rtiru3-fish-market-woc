# Modules

The Weapon of Choice: Data Engineering course has **14 modules**: 6 compulsory and 8 optional. Complete all 6 compulsory modules (1, 3, 4, 5, 6 and 7) and at least 2 optional ones. Start with module 1; if you choose module 2, do it straight after. Apart from that, you can do them in any order.

Every module follows the same shape: why it matters, what you'll learn, the tasks, a **Done when** checklist, stretch goals, what to submit in Google Classroom, and resources. Each module has a short quiz in Google Classroom.

| # | Module | Type | Time | Questions it helps answer |
|---|---|---|---|---|
| 1 | [Introduction and Setup](01-introduction-and-setup.md) | Compulsory | ~1.5 h | |
| 2 | [Git and Engineering Practice](02-git-and-engineering-practice.md) | Optional | ~1.5 h | |
| 3 | [Data Modelling](03-data-modelling.md) | Compulsory | ~2.5 h | 1 to 5 (design) |
| 4 | [Batch Ingestion](04-batch-ingestion.md) | Compulsory | ~3 h | |
| 5 | [Lake and Lakehouse Storage](05-lake-and-lakehouse-storage.md) | Compulsory | ~2.5 h | |
| 6 | [Transformation](06-transformation.md) | Compulsory | ~4 h | 1, 2, 3, 4 |
| 7 | [Orchestration](07-orchestration.md) | Compulsory | ~3 h | |
| 8 | [IaC and CI/CD](08-iac-and-cicd.md) | Optional | ~3 h | |
| 9 | [Data Quality and Observability](09-data-quality-and-observability.md) | Optional | ~2.5 h | |
| 10 | [Streaming](10-streaming.md) | Optional | ~3 h | 6 |
| 11 | [Distributed Processing](11-distributed-processing.md) | Optional | ~3 h | |
| 12 | [Governance and Security](12-governance-and-security.md) | Optional | ~2.5 h | |
| 13 | [AI-ready Data](13-ai-ready-data.md) | Optional | ~3 h | 5 |
| 14 | [Analytics, Reporting and Dashboards](14-analytics-reporting-and-dashboards.md) | Optional | ~3 h | 1, 2, 3, 4 (presented) |

Compulsory modules add up to about 16.5 hours; two optional modules add about 4 to 6 more. That fits the four training days of your batch (the last one is usually a half day) with room for stand-ups and the Q&A session. Your demo is at the Show and Tell: 5 January for batch 1, 6 January for batch 2.

The six business questions are listed in the main [README](../README.md#the-questions-your-gold-layer-must-answer). Commands, starter code and documentation links are in the [cheatsheet](../docs/cheatsheet.md).

## Your decision log

From module 1 onwards, keep a short decision log in `docs/decisions.md`: one entry per significant choice (platform, storage format, tools, modelling decisions), each with the options you considered and why you chose one. It takes two minutes per entry and it is the backbone of your demo.

```markdown
## 003. Delta Lake for the silver and gold layers
- Date: 2026-01-07
- Options: plain Parquet, Delta Lake, Apache Iceberg
- Decision: Delta Lake
- Why: time travel and MERGE for the SCD2 dimensions; works with DuckDB and Spark locally
- Consequences: need the deltalake package; Iceberg would have been better for multi-engine access
```

## Platform options used throughout

Most tasks list three ways to do them. Pick one platform in module 1 and stay with it unless you have a reason to change.

| | Azure | AWS | Local on your Mac |
|---|---|---|---|
| Lake storage | ADLS Gen2 | S3 | MinIO in Docker, or a local folder |
| Processing | Databricks or Synapse Spark | Glue or EMR | Python, DuckDB, PySpark local mode |
| Warehouse | Synapse, Fabric or Databricks SQL | Redshift or Athena | DuckDB or PostgreSQL (PostgreSQL for the roles in module 12) |
| Orchestration | Data Factory, or Airflow or Dagster | MWAA (managed Airflow) or Step Functions | Airflow or Dagster |
| Streaming | Event Hubs | Kinesis or MSK | Redpanda or Kafka in Docker |
