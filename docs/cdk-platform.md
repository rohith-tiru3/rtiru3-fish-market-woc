# Fish market platform with AWS CDK

The [CDK application](../src/infra/app.py) defines a new environment. The default stack is `fish-market-dev` in London. The existing SAM stack `fish-market-bronze` keeps its bucket, Glue database, workflow and IAM roles. Do not point the SAM deployment helper at a CDK stack.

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

The [Module 1 exercise](../modules/01-introduction-and-setup.md) uses £30. The [saved AWS screenshot](aws-budget-screenshot.png) shows US$30. This stack defaults to **US$30 per month** and sends email when actual account spend exceeds 50% or 90% (US$15 and US$27 at the default). No exchange rate is assumed. Set `BudgetUSD` at deployment to change the amount.

The budget measures account-wide spend. Two stacks in one account create two alerts against the same spend. Notifications do not stop resources or cap charges. The required `BudgetEmail` parameter is masked in CloudFormation. Supply it at deployment and keep it out of source control. See [AWS budget notifications](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-budgets-budget.html).

## Local setup and verification

Use Python 3.13, Node.js 24 and npm from the repository root. The setup script installs a project-local CLI and Python CDK library and stages Linux x86-64 dependencies for Lambda. No account lookup is required for the following checks.

```bash
bash scripts/setup_cdk.sh
bash scripts/cdk.sh synth --no-lookups --quiet
.venv/cdk/bin/python -m unittest tests.test_cdk
```

The default template is `cdk.out/fish-market-dev.template.json`. The tests synthesise dev and demo separately and check budget notifications, access policies, workflow dependencies, environment names and stack outputs. To inspect an alternative environment, run the following.

```bash
bash scripts/cdk.sh synth --no-lookups --quiet \
  -c prefix=fish-market -c environment=demo -c region=eu-west-2
```

## Optional deployment

Use a training profile with permission to deploy the stack and create AWS Budgets alerts. Check the account and Region before proceeding. Bootstrap the account and Region once if needed. Review the change set for unexpected replacements. Deployment creates billable resources and reserves four Lambda concurrency slots.

```bash
export AWS_PROFILE=rtiru-solirius AWS_DEFAULT_REGION=eu-west-2
account=$(aws sts get-caller-identity --query Account --output text)
bash scripts/cdk.sh bootstrap "aws://$account/$AWS_DEFAULT_REGION"
bash scripts/cdk.sh diff fish-market-dev
bash scripts/cdk.sh deploy fish-market-dev \
  --parameters BudgetEmail="${BUDGET_EMAIL:?Set BUDGET_EMAIL to the alert recipient}" \
  --parameters BudgetUSD=30
```

Use the same context options on every command for a non-default stack. CloudFormation manages the stack state. CDK output and locally staged packages are ignored by Git.

## Load the training snapshot

With the project Python dependencies installed, the first command uploads the fixtures and invokes the two loaders. The workflow then reuses unchanged bronze files. The price Lambda reads the committed file manifest.

```bash
stack=fish-market-dev
.venv/bin/python scripts/run_aws_bronze.py --stack "$stack" --seed
aws lambda invoke --function-name "$stack-silver-prices" /tmp/fish-market-prices.json
aws glue start-workflow-run --name "$stack-pipeline"
```

Use the [workflow inspection commands](glue-workflow.md) with `stack=fish-market-dev`. The [exporter](../scripts/export_glue_run.py) accepts `--stack fish-market-dev`.

The bucket and Glue database are retained on stack deletion to protect the data. Retained storage can continue to incur charges. Check for an existing catalogue database before reusing a deleted environment's name.
