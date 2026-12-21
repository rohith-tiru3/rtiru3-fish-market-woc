# Fish Market: Weapon of Choice starter repo

Starter repository for the **Weapon of Choice: Data Engineering** training at Solirius Reply.

Your client is a fish market in London. It started as one shop and now has three, plus a website and a phone line for bulk orders. For two years the whole business has run on **one big spreadsheet**. It freezes, nobody trusts the numbers, and the owners want answers they can't get.

Your job this week: turn that spreadsheet (and a few other sources) into a proper data platform, end to end, using the technologies you choose. That is your **Weapon of Choice**.

> If the story sounds familiar, it should: it is the fish market from *Foundations Part 2: Data Storage* in the kickoff deck. Daryl still buys mackerel (and still changes address too often), Luna still loves tuna, and nobody bought carp until it went on sale on 6 July 2024.

---

## What's in the repo

```
fish-market-woc/
├── README.md                     you are here
├── data/
│   ├── DATA_DICTIONARY.md        every file and column explained
│   ├── raw/
│   │   ├── fish_market_sales.csv     THE big spreadsheet (~17,000 rows, 2024 to 2025)
│   │   └── customer_reviews.jsonl    1,800 customer reviews with photo metadata
│   ├── reference/
│   │   ├── fish_catalogue.json       10 fish types
│   │   ├── price_list.json           official price history (valid_from / valid_to)
│   │   └── stores.csv                3 stores
│   └── stream/
│       └── order_events.jsonl        3,000 live order events from one busy Saturday
├── docs/
│   ├── cheatsheet.md             commands, starter code and documentation links
│   └── target_model.md           the gold-layer star schema to aim for
├── scripts/
│   ├── generate_data.py          regenerates all data (seeded, reproducible)
│   ├── mock_api.py               a local REST API serving fish, prices and reviews
│   └── replay_stream.py          replays order events as a live stream
├── src/                          your code goes here (suggested layout inside)
└── tests/                        your tests go here
```

## Quick start

You need Python 3.10 or later. The scripts in `scripts/` use the standard library only. For your own pipeline code, work in a virtual environment: Homebrew's Python on a Mac refuses a global `pip install`.

```bash
# 1. Make your own copy in your personal GitHub account (see "Your own repository" below),
#    then clone it
git clone https://github.com/<your-username>/fish-market-woc.git
cd fish-market-woc

# 2. Create a virtual environment and install the common packages
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. Look at the data
head -5 data/raw/fish_market_sales.csv

# 4. Start the mock API (leave it running in its own terminal)
python3 scripts/mock_api.py
curl "http://localhost:8000/"                        # lists the endpoints
curl "http://localhost:8000/prices?date=2024-07-06"

# 5. Watch the live order stream (sped up 60x)
python3 scripts/replay_stream.py --limit 5
```

Commands, starter code for each stage and links to documentation are in the [cheatsheet](docs/cheatsheet.md).

### Your own repository

Work in your own copy of this repo, owned by your **personal GitHub account**, not the Solirius organisation. Your GitHub Actions workflows, repository secrets and cloud credentials then live in your repository, and nothing you build runs or is stored in the Solirius organisation. Never push branches to `Solirius/fish-market-woc`.

1. On this repo's page, click **Use this template** > **Create a new repository**.
2. Choose **your own account** as the owner, name it `fish-market-woc`, and pick private or public (public repositories get unlimited GitHub Actions minutes; private ones have a monthly free allowance).
3. Add your buddy, and any trainer you want a review from, as collaborators: **Settings** > **Collaborators**.
4. Work in small branches and merge them into your own `main` with pull requests.

If you fork instead of using the template, fork into your personal account and turn on Actions in the fork's **Actions** tab: workflows are disabled on new forks.

---

## The data at a glance

| Source | Format | Size | How you get it | What it's for |
|---|---|---|---|---|
| Sales spreadsheet | CSV, one row per fish per order | ~17,000 rows, ~9,600 orders | File in `data/raw/` | The core of everything: messy, denormalised, wide |
| Customer reviews | JSON Lines, nested photo object | 1,800 reviews | File, or the API `/reviews` (paginated) | Semi-structured data, sentiment, lake and lakehouse |
| Fish catalogue | JSON | 10 fish | File, or the API `/fish` | Reference data, conforming messy fish names |
| Price list | JSON with validity dates | 19 price periods | File, or the API `/prices` | Slowly changing dimension, reconciliation |
| Stores | CSV | 3 stores | File | Small dimension |
| Order events | JSON Lines | 3,000 events | `replay_stream.py` | Streaming module |

Full column descriptions are in [`data/DATA_DICTIONARY.md`](data/DATA_DICTIONARY.md).

All data is **synthetic**. Names, emails, phone numbers and addresses are invented. Emails use `example.com` and phone numbers use the range reserved for drama (`07700 900xxx`). Treat it as if it were real personal data anyway: it is good practice for the governance module.

---

## Your mission

Build a platform that ingests the sources into a lake, cleans and models them in layers, and serves a gold layer that answers the owners' questions.

```
sources ──▶ bronze (raw, as received) ──▶ silver (clean, conformed) ──▶ gold (star schema) ──▶ dashboard / ML
                    orchestrated, tested, defined as code, monitored for cost
```

### The questions your gold layer must answer

1. **Sales:** weekly revenue and units by fish, store and sales channel.
2. **The carp experiment:** carp went from £35 to £15 on 6 July 2024. Did revenue go up, or only volume?
3. **Customers:** who are the top 20 customers by lifetime value? (Careful: there is no customer ID.)
4. **History:** where did each customer live at the time of each order? (Daryl moved six times.)
5. **Reviews:** do months with better reviews for a fish come before better sales of that fish?
6. **Live (streaming module):** units sold per store in the last 15 minutes.

### Data quality: what you will meet

The spreadsheet was typed by humans for two years. Expect, among other things:

- dates in more than one format, and a few dates that cannot be right
- the same fish spelled several ways
- prices stored as text, sometimes with a `£` sign
- the same sales channel written several ways
- missing and inconsistently formatted contact details
- refunds, a few totals that don't add up, and rows pasted twice
- no customer ID, and some customers who share a name

Find them, fix what you can, quarantine what you can't, and **test for them so they can't come back**. Part of your demo is explaining how you handled them.

---

## Module guide

Modules 1, 3, 4, 5, 6 and 7 are compulsory. Pick at least 2 of the optional modules: 2 and 8 to 14. Start with module 1 (and module 2 straight after, if you choose it); do the rest in any order.

Full instructions for every module, with tasks and a "Done when" checklist, are in [`modules/`](modules/README.md).

| # | Module | What to do in this repo |
|---|---|---|
| 1 | Introduction and Setup | Cloud account with a budget alert, your own copy of the repo, mock API running |
| 2 | Git and Engineering Practice (optional) | Agree a project layout in `src/`, small commits, PRs reviewed by your buddy |
| 3 | Data Modelling | Design your gold star schema; compare it with [`docs/target_model.md`](docs/target_model.md) |
| 4 | Batch Ingestion | Land the CSV and the API data (with retries and pagination) into bronze, incrementally |
| 5 | Lake and Lakehouse Storage | Bronze, silver and gold layers as Parquet, Delta or Iceberg |
| 6 | Transformation | Clean and conform into silver, model gold, with tests and docs (dbt, Spark or SQL) |
| 7 | Orchestration | One scheduled, end-to-end pipeline with dependencies, retries and backfill |
| 8 | IaC and CI/CD | Create the platform with Terraform or Bicep; deploy your pipeline code from CI |
| 9 | Data Quality and Observability | Expectations on every layer, freshness checks, alerts, lineage |
| 10 | Streaming | Publish `replay_stream.py` to Kafka, Event Hubs, Kinesis or Pub/Sub; answer question 6 |
| 11 | Distributed Processing | Regenerate with `--orders 500000` (about a million rows) and make it run well on Spark |
| 12 | Governance and Security | Classify PII, mask it below gold, least-privilege access, a data catalogue |
| 13 | AI-ready Data | Review sentiment or embeddings as features; expose gold tables to an agent via MCP |
| 14 | Analytics, Reporting and Dashboards | A dashboard on gold that answers questions 1 to 4, with shared measure definitions and a weekly report |

Resources and quizzes for each module are in [Google Classroom](https://classroom.google.com/c/ODkxOTE4NTIyNjkw).

---

## Rules of engagement

- **Your weapon, your choice.** Any cloud, any tools, or fully local with Docker. Be ready to explain why you chose them.
- **Raw data is read-only.** Never edit files in `data/raw/`. Your pipeline reads them; it does not fix them in place.
- **Your repo, not ours.** Work in your own copy in your personal GitHub account; never push to the Solirius starter repo.
- **No secrets in git.** Use environment variables or your cloud's secret store. `.env` is already in `.gitignore`.
- **Watch the money.** Set a budget alert on day 1, auto-terminate clusters, auto-suspend warehouses, and destroy resources with your IaC when you finish.
- **Ask early.** Your buddy first, then the `woc-data-channel` space in Google Chat, then the daily stand-up.

## Suggested layout for your code

```
src/
├── ingestion/        landing raw data in bronze
├── transformation/   silver and gold models
├── orchestration/    DAGs, jobs or pipelines
├── quality/          expectations and checks
└── infra/            IaC for the platform
tests/                unit tests for your own code
```

This is a suggestion. If your tools want a different structure (a dbt project, a Databricks bundle, a Dagster project), use theirs.

## Definition of done (for your demo)

- [ ] One command, or one schedule, runs the pipeline from raw files to gold
- [ ] The six questions above are answered from gold (a dashboard or saved queries)
- [ ] Data quality issues are detected by tests, and the rejected rows are kept somewhere visible
- [ ] Re-running the pipeline does not create duplicates (idempotent)
- [ ] Your infrastructure is described as code (if you took module 8)
- [ ] You can explain your tool choices and trade-offs in under 10 minutes

---

## Regenerating the data

```bash
python3 scripts/generate_data.py                    # default dataset (seed 42), what's committed
python3 scripts/generate_data.py --orders 500000    # ~950,000 rows, ~140 MB, for the Spark module (under a minute)
python3 scripts/generate_data.py --clean            # same orders, no injected data quality issues
python3 scripts/generate_data.py --seed 7           # a different, still reproducible, dataset
python3 scripts/generate_data.py --chaos            # unexpected new problems, to test your checks (module 9)
```

The generator overwrites the files in `data/`. Run `git checkout data/` to get the committed version back.

## Questions

Post in the `woc-data-channel` space in Google Chat, or bring them to the daily stand-up or the Q&A session.
