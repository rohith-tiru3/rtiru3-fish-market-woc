# Module 1: Introduction and Setup

**Compulsory** · about 1.5 hours · do this first

## Why this matters

Before you touch the fish market's data you need somewhere safe to work: a platform you understand, a budget that cannot run away, and tools that work on your laptop. Most failed data projects lose their first week to setup. You will lose an hour.

## You will learn to

- choose a platform deliberately and record why
- protect yourself from surprise cloud bills
- run the starter repo's mock API and stream replayer
- start a decision log you will use in your demo

## Tasks

1. **Choose your platform.** Azure, AWS, or fully local on your Mac. Read the Weapons slides in the kickoff deck and pick one. Write decision `001` in `docs/decisions.md` (see the [modules README](README.md#your-decision-log) for the format).
2. **Set up the account (cloud only).**
   - Create your account with the agreed email, or use your Reply account.
   - Create a **budget alert** before anything else: Azure Cost Management budget, or AWS Budgets. Alert at 50% and 90% of the £30 budget.
   - Create one resource group (Azure) or use one tagged set of resources (AWS) named `woc-<your-name>`, so you can delete everything at once later.
3. **Install your local tools.**
   - Python 3.10 or later, Git, VS Code (or your editor of choice), a SQL client such as DBeaver.
   - A virtual environment for the repo: `python3 -m venv .venv`, `source .venv/bin/activate`, then `pip install -r requirements.txt`.
   - Colima (`brew install colima docker`, then `colima start`) or Rancher Desktop. Docker Desktop needs a paid licence at a company of our size, so only use it if you already have one. On Apple silicon, prefer `arm64` images.
   - Local platform only: start MinIO and PostgreSQL in Docker, or decide to use DuckDB with a local folder as your lake.
4. **Get your own repo.** Create your own copy of [the starter repo](https://github.com/Solirius/fish-market-woc) in your **personal GitHub account** (**Use this template** > **Create a new repository**, owner = you), clone it, and push a first commit. Do not push to the Solirius repo: your Actions, secrets and cloud credentials must live in your own repository. Steps are in the README under "Your own repository".
5. **Run the moving parts.**
   - `python3 scripts/mock_api.py` and, in another terminal, `curl "http://localhost:8000/prices?date=2024-07-06"`.
   - `python3 scripts/replay_stream.py --limit 5`.
   - Open `data/raw/fish_market_sales.csv` and scroll. Note three things that look wrong.
6. **Agree how you'll work with your buddy.** When you'll sync, and how you'll review each other's pull requests.

## Done when

- [ ] Platform chosen and decision `001` written
- [ ] Budget alert created (cloud) with a screenshot in `docs/`
- [ ] Your own copy of the repo exists in your personal account, with a first commit pushed
- [ ] The mock API answers and the stream replays on your machine
- [ ] Three suspected data problems noted in `docs/first-look.md`

## Stretch

- Write a `Makefile` or `justfile` with `make api` and `make stream` targets.
- Add a `.env.example` listing every setting your pipeline will need, with no real values.

## Submit in Google Classroom

The link to your repository, and the budget alert screenshot (or "local platform").

## Resources

- Colima: <https://github.com/abiosoft/colima> · Rancher Desktop: <https://rancherdesktop.io/>
- Azure budgets: <https://learn.microsoft.com/azure/cost-management-billing/costs/tutorial-acm-create-budgets>
- AWS Budgets: <https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-create.html>
- MinIO in Docker: <https://min.io/docs/minio/container/index.html>
- [Cheatsheet](../docs/cheatsheet.md): commands, starter code and documentation links
- Kickoff deck: Foundations Part 1 and Part 2
