# Module 14: Analytics, Reporting and Dashboards

**Optional** · about 3 hours · after module 6

## Why this matters

The owners will never read your SQL. The gold layer only earns its keep when a shop manager can open a report on Monday morning and decide how much carp to order. This module turns your gold tables into a dashboard people trust: one definition of revenue, numbers that match the pipeline, and a clear signal when the data is late or incomplete.

## You will learn to

- design a report around the decisions people make, not around the tables you have
- define measures once (a semantic layer) so every chart agrees
- connect a BI tool to gold with read-only access
- choose charts that answer the question without misleading
- refresh and share reports automatically after the pipeline runs

## Tasks

1. **Pick your tool.** Azure: Power BI (Desktop is free) or Microsoft Fabric. AWS: Amazon QuickSight. Local: Metabase or Apache Superset in Docker, Evidence (SQL and Markdown), or Streamlit. Write a decision record.
2. **Write a short brief.** Two audiences: the owners (a monthly overview) and the shop managers (a weekly view of their store). For each, list the decisions they make and the three to five numbers they need for them.
3. **Connect to gold, read-only.** Use a dedicated reporting user or role that can read gold and nothing else (this links to module 12). Locally, open DuckDB in read-only mode, or serve gold from PostgreSQL.
4. **Define the measures once.** At least: revenue, units, orders, average order value and distinct customers. State whether revenue includes refunds. Put the definitions in one place: the BI tool's semantic model, dbt's semantic layer, or a gold view. Document each one.
5. **Build the dashboard.** Answer questions 1 to 4 from the main README:
   - weekly revenue and units, filterable by fish, store and channel
   - the carp price cut: units and revenue per day before and after 6 July 2024, with the date marked
   - the top 20 customers by lifetime value
   - one customer's address history (Daryl is a good test)
   - a row of headline figures at the top, each compared with the previous period
6. **Show the data's health.** Display when the data was last loaded and how many rows were rejected, so nobody trusts a stale or partial report by accident.
7. **Refresh and share.** Refresh the dashboard after the pipeline runs (trigger it from module 7's orchestrator if you can), and produce a weekly report for the shop managers: a PDF export, a scheduled email or a shared link.
8. **Test it on a person.** Ask your buddy to answer a question using only the dashboard. Note what confused them and fix one thing.

## Done when

- [ ] The dashboard answers questions 1 to 4 from gold
- [ ] Every measure is defined once and documented
- [ ] The BI tool reads gold with a read-only account
- [ ] Data freshness and rejected-row counts are visible on the dashboard
- [ ] It refreshes after a pipeline run without manual steps
- [ ] Your buddy answered a question with it, unaided

## Stretch

- Row-level security: each shop manager sees only their own store.
- Add question 5 (reviews and sales), or a live tile for question 6 if you took module 10.
- Dashboards as code: keep the report definition in Git (a Power BI project file, an Evidence project or a Superset export) and review changes in pull requests.

## Submit in Google Classroom

Screenshots or a short screen recording of the dashboard, your brief, and the link to your measure definitions.

## Resources

- Power BI: <https://learn.microsoft.com/power-bi/>
- Amazon QuickSight: <https://docs.aws.amazon.com/quicksight/>
- Metabase: <https://www.metabase.com/docs/latest/> · Apache Superset: <https://superset.apache.org/docs/intro>
- Evidence: <https://docs.evidence.dev/> · Streamlit: <https://docs.streamlit.io/>
- dbt semantic layer (MetricFlow): <https://docs.getdbt.com/docs/build/about-metricflow>
- [`docs/target_model.md`](../docs/target_model.md) for the gold tables
