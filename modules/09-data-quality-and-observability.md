# Module 9: Data Quality and Observability

**Optional** · about 2.5 hours · after module 6

## Why this matters

The owners stopped trusting the spreadsheet because nobody noticed when it was wrong. Tests tell you a rule is broken; observability tells you the data is late, smaller than usual, or flowing from somewhere unexpected, before a manager spots it in a dashboard.

## You will learn to

- put quality checks on every layer, not just the end
- monitor freshness and volume, not only correctness
- trace lineage from a dashboard number back to a raw file
- alert the right person with enough context to act

## Tasks

1. **Checks per layer.**
   - Bronze: the file arrived, is not empty, has the expected columns.
   - Silver: your data contract (types, nulls, accepted values), plus the rejected-row rate below a threshold you choose.
   - Gold: keys unique, facts join to dimensions, revenue reconciles with silver.
2. **Freshness.** Fail or warn if the latest order or review is older than you expect.
3. **Volume anomaly.** Compare today's row count with the recent average and warn on a large deviation.
4. **Break it on purpose.** Regenerate the data with `python3 scripts/generate_data.py --chaos`: it adds fish spellings and a sales channel your rules have never seen, quantities written in words, order dates in the future and a renamed column. Show which checks catch each problem, then restore the committed data with `git checkout data/`. (A different `--seed` only changes the volumes, not the kinds of problem.)
5. **Quality report.** One place (a table, a page, a dashboard) showing checks run, passed, failed and warnings, per run.
6. **Lineage.** Show how `fact_sales.line_total_gbp` traces back to the raw CSV: dbt docs lineage, OpenLineage with Marquez, or your platform's catalogue.
7. **Alerting.** Route failures to a channel with the check name, the table, the failing count and a link to the run.

Tool options: dbt tests and source freshness, Great Expectations (GX), Soda Core, Elementary for dbt, or your platform's built-in features (Databricks Lakehouse Monitoring, AWS Glue Data Quality).

## Done when

- [ ] Checks on bronze, silver and gold
- [ ] Freshness and volume checks in place
- [ ] A deliberately broken dataset is caught, and you can show which checks fired
- [ ] A quality report exists and updates every run
- [ ] Lineage from a gold column to the raw file can be shown
- [ ] An alert has fired

## Stretch

- Publish data contracts and fail the pipeline when a producer breaks one.
- Track the rejected-row rate over time as a chart.

## Submit in Google Classroom

A screenshot of your quality report after the broken run, and of your lineage view.

## Resources

- dbt source freshness: <https://docs.getdbt.com/docs/deploy/source-freshness>
- Great Expectations: <https://docs.greatexpectations.io/> · Soda Core: <https://docs.soda.io/>
- Elementary: <https://docs.elementary-data.com/>
- OpenLineage: <https://openlineage.io/docs/> · Marquez: <https://marquezproject.ai/>
