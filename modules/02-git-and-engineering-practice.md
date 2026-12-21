# Module 2: Git and Engineering Practice

**Optional** · about 1.5 hours · best done straight after module 1

## Why this matters

Data pipelines are software. The fish market's spreadsheet failed partly because nobody could see who changed what. Your platform will be different: every change versioned, reviewed and checked automatically.

## You will learn to

- structure a data project so others can find their way around
- work in small branches and pull requests, reviewed by your buddy
- catch style and SQL problems automatically before they reach review
- keep secrets out of Git

## Tasks

1. **Agree a layout.** Use the suggested `src/` layout from the main README, or the layout your tools expect (a dbt project, a Dagster project, a Databricks asset bundle). Write decision `002`.
2. **Branching.** In your own repository, work in short-lived feature branches off `main` (for example `feat/ingest-reviews`), merged back with a pull request. Add your buddy as a collaborator so they can review. Keep each PR small enough to review in 10 minutes.
3. **Commit messages.** Use a consistent style, for example Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`).
4. **Automate checks with pre-commit.**
   - `pip install pre-commit`, add a `.pre-commit-config.yaml` with at least: trailing whitespace, end-of-file, a Python linter and formatter (Ruff), and a SQL linter (SQLFluff) if you will write SQL.
   - Add a check that blocks large files and private keys (`check-added-large-files`, `detect-private-key`).
   - `pre-commit install` and run `pre-commit run --all-files`.
5. **A pull request template.** Add `.github/pull_request_template.md` with: what changed, how it was tested, which business question or module it serves.
6. **Secrets.** Read settings from environment variables. Keep a `.env.example`, never a `.env`, in Git. If you use the cloud, plan where secrets will live (Key Vault, Secrets Manager).
7. **Review.** Open two small PRs (for example, the pre-commit setup and your decision log) and have your buddy review them. Review two of theirs.

## Done when

- [ ] Project layout agreed and decision `002` written
- [ ] pre-commit installed and passing on the whole repo
- [ ] PR template in place
- [ ] Two PRs reviewed by your buddy and merged; two of theirs reviewed by you
- [ ] No secrets or `.env` files in the Git history

## Stretch

- Protect your `main` branch so changes only arrive through reviewed PRs.
- Add a GitHub Actions workflow that runs `pre-commit run --all-files` on every PR (module 8 builds on this).

## Submit in Google Classroom

Links to the two PRs you opened and the two you reviewed.

## Resources

- Pro Git book: <https://git-scm.com/book/en/v2>
- Conventional Commits: <https://www.conventionalcommits.org/>
- pre-commit: <https://pre-commit.com/> · Ruff: <https://docs.astral.sh/ruff/> · SQLFluff: <https://docs.sqlfluff.com/>
- GitHub pull requests: <https://docs.github.com/pull-requests>
