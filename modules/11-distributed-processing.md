# Module 11: Distributed Processing

**Optional** · about 3 hours · after module 6

## Why this matters

The fish market has gone national. Your pipeline that ran in seconds on 17,000 rows now has to handle a million, and soon far more. Spark spreads the work across many cores or machines (Foundations Part 1), but only if you help it: bad partitioning or the wrong join can make a cluster slower than a laptop, and expensive.

## You will learn to

- run your transformations on Spark
- read the Spark UI and a query plan
- choose partitioning, file sizes and join strategies
- weigh run time against cost

## Tasks

1. **Make big data.** `python3 scripts/generate_data.py --orders 500000` gives about 950,000 rows (around 140 MB of CSV). Keep the default dataset somewhere too, so you can switch back.
2. **Run Spark.**
   - Local: `pip install pyspark` (needs Java 17 or 21), local mode using all cores.
   - Spark 4 has ANSI mode on by default, so casting text such as `£9.50` to a number throws an error instead of returning null. Use `try_cast` and handle the nulls.
   - Azure: Databricks or Synapse Spark. AWS: Glue or EMR Serverless.
3. **Port your silver and gold logic** from module 6 to PySpark or Spark SQL (or run dbt on Spark).
4. **Measure.** Time each stage. Record the same pipeline on DuckDB or pandas for comparison. At what size does Spark start to win on your machine?
5. **Read the plan.** Use `explain()` and the Spark UI to find the most expensive stage and any shuffle.
6. **Optimise one thing, with before and after numbers:**
   - broadcast the small dimensions in joins
   - repartition or coalesce so output files are a sensible size (aim for files of roughly 100 MB or more, not thousands of tiny ones)
   - cache a DataFrame you reuse
   - partition gold by month and check partition pruning
7. **Cost (cloud).** Estimate the cost of one run, and set clusters to auto-terminate.

## Done when

- [ ] The pipeline runs on Spark with the large dataset
- [ ] A timings table compares Spark with your single-machine engine
- [ ] One optimisation shows a measured before and after
- [ ] A screenshot of the Spark UI with your notes on the slowest stage
- [ ] Clusters auto-terminate (cloud)

## Stretch

- Try 2,000,000 orders and find where your laptop or cluster runs out of memory, then fix it.
- Compare Spark with Polars or DuckDB at each size and chart the crossover.

## Submit in Google Classroom

Your timings table and the before and after numbers for your optimisation.

## Resources

- PySpark: <https://spark.apache.org/docs/latest/api/python/index.html>
- Spark performance tuning: <https://spark.apache.org/docs/latest/sql-performance-tuning.html>
- Spark web UI: <https://spark.apache.org/docs/latest/web-ui.html>
- Databricks: <https://docs.databricks.com/> · EMR Serverless: <https://docs.aws.amazon.com/emr/latest/EMR-Serverless-UserGuide/emr-serverless.html>
