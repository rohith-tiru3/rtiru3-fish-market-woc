# Module 3: Data Modelling

**Compulsory** · about 2.5 hours

## Why this matters

The spreadsheet has one row per fish per order, with the customer copied onto every row and no customer ID. Before you write any pipeline you need to know what the business is made of (orders, customers, fish, prices, stores) and what shape the answers should take. Foundations Part 2 told the story; now you design it.

## You will learn to

- profile a raw dataset quickly and honestly
- state the grain of a table in one sentence
- design a normalised model and a star schema, and explain when each is right
- decide how to identify a customer when there is no key
- choose slowly changing dimension types

## Tasks

1. **Profile the spreadsheet.** DuckDB is the quickest way, on any platform:
   ```sql
   -- the DuckDB command line: brew install duckdb, then run: duckdb
   -- (pip install duckdb gives you the Python package only, without the duckdb command)
   CREATE TABLE raw AS SELECT * FROM read_csv('data/raw/fish_market_sales.csv', all_varchar = true);
   SUMMARIZE raw;
   SELECT "Fish", count(*) FROM raw GROUP BY ALL ORDER BY 2 DESC;
   ```
   Record row counts, distinct values per column, null counts, and every problem you find in `docs/profiling.md`.
2. **Find the entities.** List the business entities hiding in the spreadsheet and the reference files. For each: its natural key (if any), its attributes, and which source it comes from.
3. **Draw the normalised (3NF) model** the fish market should have had as an operational database. Use Mermaid `erDiagram` so it renders on GitHub.
4. **Design the gold star schema.** For `fact_sales` and `fact_reviews`, write the grain in one sentence, then list measures and foreign keys. Design each dimension. Only then compare with [`docs/target_model.md`](../docs/target_model.md) and note where you differ and why.
5. **Customer identity.** There is no customer ID and some customers share a name. Propose a rule to build `customer_id` (for example: normalised email, else normalised phone, else name plus postcode) and test it against the data: how many customers do you get? Which rows are ambiguous?
6. **History.** Decide which dimensions need history and which SCD type: customer addresses, fish prices. Sketch how the carp price change on 6 July 2024 appears in `dim_fish`.
7. **Silver data contract.** For the cleaned sales table, write the contract: column names, types, nullability, allowed values and the rule for each. This is what module 6 will implement and test.

## Done when

- [ ] `docs/profiling.md` lists at least 8 distinct data quality problems with examples
- [ ] Mermaid diagrams for the normalised model and your star schema are committed
- [ ] Every fact table has a one-sentence grain
- [ ] Customer identity rule written, with the number of customers it produces
- [ ] SCD choices recorded as decisions
- [ ] Silver data contract committed

## Stretch

- Model a snowflake variant of `dim_fish` (fish, category, origin) and argue for or against it.
- Design how refunds should appear: negative facts, a separate fact table, or a flag.

## Submit in Google Classroom

Link to the PR containing your diagrams, grain statements and data contract.

## Resources

- Kickoff deck, Foundations Part 2: normalisation, star schema, snowflake schema, keeping history
- Kimball Group, dimensional modelling techniques: <https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/>
- DuckDB CSV import: <https://duckdb.org/docs/data/csv/overview> · SUMMARIZE: <https://duckdb.org/docs/guides/meta/summarize>
- Mermaid ER diagrams: <https://mermaid.js.org/syntax/entityRelationshipDiagram.html>
