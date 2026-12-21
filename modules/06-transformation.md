# Module 6: Transformation

**Compulsory** · about 4 hours · the biggest module

## Why this matters

This is where the spreadsheet becomes trustworthy. You will turn bronze into clean, typed, conformed silver tables, then into the gold star schema that answers the owners' questions, with tests that prove it and documentation that explains it.

## You will learn to

- clean and conform messy data with clear, testable rules
- quarantine bad rows instead of silently dropping them
- build SCD type 2 dimensions
- model a star schema in SQL, dbt or Spark
- write data tests and generate documentation

## Tasks

1. **Pick your tool.** dbt (with the adapter for your warehouse, for example `dbt-duckdb`, `dbt-postgres`, `dbt-databricks`), Spark SQL or PySpark, or plain SQL scripts. Write decision record.
2. **Silver: clean the sales.** Implement your module 3 data contract. At a minimum:
   - parse every date format into a timestamp, and decide what to do with impossible years
   - conform fish names to `fish_catalogue.json` (build an alias table for typos and variants)
   - turn `Unit Price` and `Line Total` into decimals, removing `£`
   - standardise `Sales Channel` to `walk_in`, `online`, `phone`
   - normalise names, emails, phones and postcodes
   - remove exact duplicate rows
   - flag refunds (`is_refund`)
   - check `Line Total` against `Quantity × Unit Price × (1 − Discount)` and the price list for that date
3. **Quarantine.** Rows that fail a rule go to `silver.sales_rejected` with the reason. Nothing disappears silently.
4. **Customer key.** Apply your identity rule from module 3 to produce `customer_id`.
5. **Gold.** Build `dim_date`, `dim_store`, `dim_channel`, `dim_fish` (SCD2 on price, from the price list) and `dim_customer` (SCD2 on address), then `fact_sales` joined to the dimension rows valid on the order date. Add `fact_reviews` from the reviews.
6. **Answer questions 1 to 4** from gold as saved queries or models: weekly sales; the carp price cut; top 20 customers; customer address at the time of each order.
7. **Test.** At least: unique and not-null keys, accepted values for channel, relationships from facts to dimensions, and one custom test that line totals reconcile.
8. **Document.** Describe every gold table and column (dbt `docs generate`, or a Markdown data dictionary).

## Done when

- [ ] Silver sales table matches your data contract
- [ ] Row counts reconcile: raw rows = silver rows + rejected rows + duplicates removed
- [ ] Every rejected row has a reason
- [ ] `dim_customer` and `dim_fish` keep history (show the carp price change and one moved customer)
- [ ] Questions 1 to 4 answered from gold
- [ ] All tests pass; documentation generated

## Stretch

- Make the gold models incremental, so a rerun processes only new days.
- Add a snapshot of `dim_customer` with dbt snapshots instead of hand-written SCD2 logic, and compare.

## Submit in Google Classroom

Link to your transformation PR, your reconciliation numbers, and your answers to questions 1 to 4.

## Resources

- dbt: <https://docs.getdbt.com/docs/introduction> · free course, dbt Fundamentals: <https://learn.getdbt.com/>
- dbt data tests: <https://docs.getdbt.com/docs/build/data-tests> · snapshots (SCD2): <https://docs.getdbt.com/docs/build/snapshots>
- dbt-duckdb adapter: <https://github.com/duckdb/dbt-duckdb>
- Spark SQL guide: <https://spark.apache.org/docs/latest/sql-programming-guide.html>
- [`docs/target_model.md`](../docs/target_model.md) and [`data/DATA_DICTIONARY.md`](../data/DATA_DICTIONARY.md)
