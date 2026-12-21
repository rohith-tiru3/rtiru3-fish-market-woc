# Module 5: Lake and Lakehouse Storage

**Compulsory** · about 2.5 hours

## Why this matters

A folder of CSVs is not a data platform. Columnar files and open table formats give you fast analytical queries, reliable updates, history you can travel back to, and the freedom to query the same data from several engines. This is the lakehouse idea from Foundations Part 2, made real.

## You will learn to

- organise a lake into bronze, silver and gold layers
- store data as Parquet and explain why it beats CSV for analytics
- use an open table format (Delta Lake or Apache Iceberg) for updates and time travel
- partition data sensibly, and recognise when not to

## Tasks

1. **Layers.** Create the three layers (containers, buckets or folders) and agree the naming of tables in each. Write who can write to each layer (only the pipeline).
2. **CSV vs Parquet.** Convert the raw sales spreadsheet to Parquet (all columns as strings for now; typing is module 6). Compare file size and the time for one aggregate query on each. Record the numbers.
3. **Choose a table format.** Delta Lake or Apache Iceberg. Write decision record. Create one table, for example `silver.prices` from `price_list.json`.
4. **Updates and time travel.** On that table:
   - insert the data, then change one price with an `UPDATE` or `MERGE`
   - list the table's history (Delta) or snapshots (Iceberg)
   - query the version before your change
5. **Partitioning.** Partition a copy of the sales data by order month. How many files do you get? At this data size, is partitioning helping or hurting? Write your conclusion.
6. **Schema evolution.** Add a column to the table (for example `is_promotion`). What happens to old rows?

| | Azure | AWS | Local |
|---|---|---|---|
| Storage | ADLS Gen2 | S3 | MinIO or a local folder |
| Table format | Delta (Databricks, Fabric, Synapse) | Iceberg (Athena, Glue) or Delta | `deltalake` or `pyiceberg` Python packages; DuckDB reads both |

## Done when

- [ ] Bronze, silver and gold layers exist with an agreed naming convention
- [ ] CSV vs Parquet size and query-time comparison recorded
- [ ] One Delta or Iceberg table with at least two versions, and a query against the older one
- [ ] Partitioning experiment and conclusion recorded
- [ ] Decision record for your table format

## Stretch

- Run `OPTIMIZE` or compaction and show the file count before and after.
- Query the same Iceberg or Delta table from two different engines.

## Submit in Google Classroom

Your comparison numbers and a screenshot or output of the time-travel query.

## Resources

- Delta Lake: <https://docs.delta.io/latest/index.html> · delta-rs Python: <https://delta-io.github.io/delta-rs/>
- Apache Iceberg: <https://iceberg.apache.org/docs/latest/> · PyIceberg: <https://py.iceberg.apache.org/>
- DuckDB with Delta: <https://duckdb.org/docs/extensions/delta> · with Iceberg: <https://duckdb.org/docs/extensions/iceberg>
- Medallion architecture (Databricks): <https://www.databricks.com/glossary/medallion-architecture>
- Kickoff deck, Foundations Part 2: data lakes, metadata, lakehouses
