# Fish market platform with AWS CDK

The [CDK application](../src/infra/app.py) defines a new environment. The default stack is `fish-market-dev` in London. The existing SAM stack `fish-market-bronze` keeps its bucket, Glue database, workflow and IAM roles. Do not point the SAM deployment helper at a CDK stack.

## CDK source

The [stack](../src/infra/market.py) assembles the following components. It preserves the existing CDK resource identifiers for the lake, catalogue, jobs and roles. It does not import the live SAM stack.

| Component | Responsibility |
|---|---|
| [Lake and pipeline access](../src/infra/lake.py) | Define the three layer locations, enforce allowed writers and reject grants to the wrong layer during synthesis. |
| [Functions](../src/infra/compute.py) | Package the file and API loaders, request dependencies, IAM-authenticated mock API and per-function logs. |
| [Pricing](../src/infra/pricing.py) | Configure the silver prices Lambda, Glue database and Athena workgroup. |
| [Orchestration](../src/infra/workflow.py) | Package the transformation code, define six jobs and restrict publication to reading the five preceding stage reports. |
| [Cost alerts](../src/infra/budget.py) | Create the monthly budget before the lake bucket. |

## Resources and access

The [platform stack](../src/infra/market.py) creates one private, encrypted, versioned S3 bucket per environment. Bronze, silver and gold are S3 key prefixes. Their locations are stack outputs. Objects appear under the prefixes when the pipeline writes its first batch.

| Layer | Data | Permitted pipeline writers |
|---|---|---|
| `bronze/` | Original files and API responses | File and API loader Lambdas, each limited to its own subdirectory |
| `silver/` | Cleaned sales, rejected lines, duplicate audit, review snapshot, reference data and separate Iceberg prices | Silver Glue job under `sales/workflow/` and price Lambda under `prices/` |
| `gold/` | Run-specific DuckDB database containing dimensions, facts and reporting views | Gold Glue job under `workflow/` |

The bucket policy denies insecure transport and rejects layer writes outside the named roles. The ten execution roles each trust one service. Their separate permissions limit access to the required objects, metadata, functions and logs. The mock Lambda reads the incoming API fixtures. The HTTP API requires IAM authentication and the mock checks the loader role. The test job reads the gold candidate and writes a test result. The publishing job reads stage summaries and writes the final report.

The [workflow](../src/infra/workflow.py) starts both ingestion jobs together, waits for both to succeed, then runs silver, gold, tests and publication in sequence. API ingestion allows two retries with a 15-second application delay. CDK stages the packaged Python shell script and SQL as a content-addressed asset. Each job can read that asset. The [price Lambda](../src/transformation/silver_prices.py) uses an environment-specific Glue database and Athena workgroup. Its first invocation after file ingestion creates the Iceberg table. It remains separate from the six-job workflow.

## Budget

The [Module 1 exercise](../modules/01-introduction-and-setup.md) uses £30. The [saved AWS screenshot](aws-budget-screenshot.png) shows US$30. This stack defaults to **US$30 per month** and sends email when actual account spend exceeds 50% or 90% (US$15 and US$27 at the default). No exchange rate is assumed. For a £30 target, set `BudgetUSD` to the agreed USD equivalent at deployment and review it as exchange rates change.

The budget measures account-wide spend. Two stacks in one account create two alerts against the same spend. Notifications do not stop resources or cap charges. The required `BudgetEmail` parameter is masked in CloudFormation. Supply it at deployment and keep it out of source control. See [AWS budget notifications](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-budgets-budget.html).

## Local setup and verification

Use Python 3.13, Node.js 24 and npm from the repository root. The setup script installs a project-local CLI and Python CDK library and stages Linux x86-64 dependencies for Lambda. No account lookup is required for the following checks.

```bash
bash scripts/setup_cdk.sh
bash scripts/cdk.sh synth --no-lookups --quiet
.venv/cdk/bin/python -m unittest tests.test_cdk
```

## Select an environment with one command

The [platform command](../scripts/platform.py) reads defaults from [cdk.json](../cdk.json). Use the same target arguments for `synth`, `diff` and `deploy`. The environment is positional and defaults to `dev`. The name prefix defaults to `fish-market` and the Region to `eu-west-2`.

```bash
# Generate each template locally
python3 scripts/platform.py synth dev
python3 scripts/platform.py synth demo
python3 scripts/platform.py synth demo --prefix coastal --region eu-west-1
```

| Target | Stack | Workflow | Glue database |
|---|---|---|---|
| Default | `fish-market-dev` | `fish-market-dev-pipeline` | `fish_market_dev_silver` |
| Demo | `fish-market-demo` | `fish-market-demo-pipeline` | `fish_market_demo_silver` |
| Custom example | `coastal-demo` | `coastal-demo-pipeline` | `coastal_demo_silver` |

Each stack gets its own S3 bucket, functions, roles and workflow. Local assemblies are written to `cdk.out/<region>/<prefix>-<environment>/`. Use lowercase names with digits and single hyphens, starting with a letter. The combined stack name is limited to 40 characters. The live SAM name `fish-market-bronze` is reserved.

## Remote state and concurrent deployments

[Decision 012](decisions.md#decision-012--remote-stack-state-and-concurrent-deployments) applies to both environments. A normal CDK deployment submits a template to CloudFormation. Each deployed stack has its own remote state in the target account and Region. Synthesis alone creates no remote state.

Inspect the target before deployment. These commands read stack status and recent events without printing stack parameters.

```bash
stack=fish-market-dev
aws cloudformation describe-stacks --profile rtiru-solirius --region eu-west-2 \
  --stack-name "$stack" --query 'Stacks[0].[StackName,StackStatus,LastUpdatedTime]'
aws cloudformation describe-stack-events --profile rtiru-solirius --region eu-west-2 \
  --stack-name "$stack" --max-items 10 \
  --query 'StackEvents[].[Timestamp,LogicalResourceId,ResourceStatus]'
```

A new environment has no stack until its first deployment. If an operation is in progress, wait for it to finish. Inspect any rollback before retrying. Rerun `bash scripts/cdk.sh diff "$stack"` against the resulting state. There is no lock file to delete or force-unlock. A status check is informational and cannot reserve the stack.

To check Git exclusions and the deployment wrapper without contacting AWS, run `.venv/bin/python -m unittest discover -s tests -p test_infra_state.py`.

## Optional deployment

Use a training profile with permission to deploy the stack and create AWS Budgets alerts. Check the account and Region before proceeding. Bootstrap the account and Region once if needed. Review the change set for unexpected replacements. Deployment creates billable resources and reserves four Lambda concurrency slots.

```bash
export AWS_PROFILE=rtiru-solirius AWS_DEFAULT_REGION=eu-west-2
account=$(aws sts get-caller-identity --query Account --output text)
bash scripts/cdk.sh bootstrap "aws://$account/$AWS_DEFAULT_REGION"
python3 scripts/platform.py diff dev
python3 scripts/platform.py diff demo
```

Set `BUDGET_EMAIL` in the shell or secret store before deploying. Optionally set `BUDGET_USD` to override the budget. After setup and bootstrap, each of these commands deploys one environment. The second creates a separate platform without copying dev data. Use `--profile` to override the active AWS profile.

```bash
python3 scripts/platform.py deploy dev
python3 scripts/platform.py deploy demo
```

Bootstrap each new account and Region before its first deployment. Review any CDK permission prompts. CloudFormation manages stack state.

## Load the training snapshot

With the project Python dependencies installed, the first command uploads the fixtures and invokes the two loaders. The workflow then reuses unchanged bronze files. The price Lambda reads the committed file manifest.

```bash
stack=fish-market-dev
.venv/bin/python scripts/run_aws_bronze.py --stack "$stack" --seed
aws lambda invoke --function-name "$stack-silver-prices" /tmp/fish-market-prices.json
aws glue start-workflow-run --name "$stack-pipeline"
```

Use the [workflow inspection commands](glue-workflow.md) with `stack=fish-market-dev`. The [exporter](../scripts/export_glue_run.py) accepts `--stack fish-market-dev`.

See the [verified teardown exercise](cdk-teardown.md) for the isolated exception. In dev and demo, the bucket and Glue database are retained on stack deletion to protect the data. Retained storage can continue to incur charges. Check for an existing catalogue database before reusing a deleted environment's name.

## Pull request CI

The [workflow](../.github/workflows/pull-request.yml) is scoped to `rohith-tiru3/rtiru3-fish-market-woc`. It checks the proposed merge with the PR base. It runs the Module 2 hooks across the checkout and applies the 500 KB limit to new files in the PR, including files already committed on the branch.

The test suite uses Moto for S3 integration tests. It synthesises real CDK templates and checks IAM, storage, cost alerts and the Glue graph. The [clean batch test](../tests/test_clean_pipeline.py) runs the generator with `--clean` in a temporary directory. It requires zero duplicates, rejections, price warnings and total corrections, then checks sales and review counts, revenue, keys, relationships, channels and line totals. The original fixtures remain available for the rejection tests.

The [plan script](../scripts/cdk_plan.py) compares synthesised resources for dev and demo by logical ID and definition. When the base has no CDK app, all resources count as additions. The Actions summary shows counts. A separate job updates one comment on eligible same-repository PRs. Forks and Dependabot use the summary. A denied comment does not fail the checks. The comparison cannot detect live drift, identify every replacement or predict the effect of parameter overrides. Run a trusted `diff` before deployment.

PR checks require no AWS credentials. The comment job receives GitHub's temporary token with pull request write permission and runs no checked-out code. Keep any future credentials in the [personal repository's Actions secrets](https://github.com/rohith-tiru3/rtiru3-fish-market-woc/settings/secrets/actions). Never use Solirius organisation secrets for this training project. Do not pass deployment credentials to pull request code.

To reproduce from a clean checkout with Python 3.13 and Node 24, activate a virtual environment and run the following from the repository root.

```bash
python -m pip install -r requirements-ci.txt
pre-commit run --all-files
bash scripts/setup_cdk.sh
python -m unittest discover -s tests -v
python scripts/cdk_plan.py origin/main
```

After the first hosted run, select **Pre-commit, tests and CDK** as a required status check in the personal repository's branch ruleset. The comment job is informational.

## Continuous deployment on merge

The [dev workflow](../.github/workflows/deploy-dev.yml) runs on pushes to `main` in `rohith-tiru3/rtiru3-fish-market-woc`. It checks GitHub's associated pull requests for a merged PR targeting this repository's `main` with the exact commit SHA. A direct push without a matching merge skips deployment. If GitHub has not yet associated the merge, inspect the notice and rerun the workflow while that commit is still current.

The verification job checks out the merged SHA and reruns pre-commit, the full test suite, the clean data transformations and CDK synthesis. It has no AWS credentials. After success, the deployment job checks that the revision is still current, assumes the dev role via OIDC and runs an unattended CDK deployment. Only one dev deployment can run at a time. A new merge cannot cancel an active deployment.

### One-time setup in the personal repository

1. Bootstrap the target account in London as described above. Follow [GitHub's AWS OIDC guide](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) to configure a dedicated AWS role. Restrict its trust to the GitHub provider, audience `sts.amazonaws.com` and the exact subject for this repository's `dev` environment. For the standard subject format this is `repo:rohith-tiru3/rtiru3-fish-market-woc:environment:dev`. Verify the actual subject if the repository uses immutable IDs or custom claims. Grant only the CDK bootstrap role assumptions and asset publishing permissions needed for dev. Limit the CloudFormation execution role to this platform.
2. Create the [GitHub environment](https://github.com/rohith-tiru3/rtiru3-fish-market-woc/settings/environments) named `dev`. Restrict deployment branches to `main`, exclude tags and omit required reviewers for automatic deployment. Protect `main` with required PR review and the CI check. Review workflow and IAM changes before merge because the deployment uses `--require-approval never`.
3. Under [Settings → Secrets and variables → Actions](https://github.com/rohith-tiru3/rtiru3-fish-market-woc/settings/secrets/actions), set repository secrets `AWS_DEV_ROLE_ARN` and `BUDGET_EMAIL`. Optionally set repository variable `BUDGET_USD`. Use the personal repository only. No AWS access keys are needed.
4. After merging, open **Actions → Deploy merged pipeline to dev**. Confirm both jobs ran and verify the SHA and outcome in the job summary. A skipped deployment is not evidence of a release.

The target is `fish-market-dev` in `eu-west-2`. The deployment updates the stack, including Lambda code, Glue scripts and bundled transformation SQL. It leaves the live SAM stack and demo alone. It does not seed data or start a Glue run. A new environment needs the initial fixtures described above. For recovery, inspect CloudFormation events and merge a reviewed revert through the same workflow.
