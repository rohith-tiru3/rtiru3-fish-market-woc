# CDK destroy and recreate exercise

This exercise targets the empty `fish-market-teardown` stack in London. The live SAM stack, normal dev and demo environments, GitHub deployment settings and shared CDK bootstrap resources are outside the teardown. CDK uses `deploy` for the equivalent of Terraform's `apply`.

## Evidence

On 27 December 2026, CloudFormation recorded completion events for all 52 application resources in each phase. CDK displayed 53 events at completion because it included the stack itself.

| Phase | Completed (UTC) | CloudFormation status | Resources | Stack UUID |
|---|---|---|---:|---|
| Initial deploy | 10:28:48 | CREATE_COMPLETE | 52 | `2013d760-01e0-11f2-bdc8-06fff9205b9b` |
| Destroy | 10:31:49 | DELETE_COMPLETE | 52 | `2013d760-01e0-11f2-bdc8-06fff9205b9b` |
| Redeploy | 10:33:20 | CREATE_COMPLETE | 52 | `c074d150-01e0-11f2-ab1d-06ffd95a1cf1` |

The original S3 bucket returned HTTP 404 after deletion. The recreated stack has a different bucket and the same 52 logical resource IDs and types. Both original templates retrieved from CloudFormation matched exactly. The [recorded evidence](cdk-teardown-evidence.json) includes the full resource inventory and UTC timestamps. The live SAM stack remained at its 24 December update. No pipeline runs were started.

## CDK output

Completion lines from the destroy and subsequent deploy logs, in execution order.

```text
fish-market-teardown |  53 | 10:31:49 AM | DELETE_COMPLETE         | AWS::CloudFormation::Stack     | fish-market-teardown
✅  fish-market-teardown: destroyed
fish-market-teardown | 53/53 | 10:33:20 AM | CREATE_COMPLETE         | AWS::CloudFormation::Stack     | fish-market-teardown
✨  Deployment time: 71s
```

## Repeat the exercise

Use an account bootstrapped for CDK in London and the [local CDK setup](cdk-platform.md#local-setup-and-verification). Run from the repository root with boto3 installed. Supply `BUDGET_EMAIL` privately. The exercise creates billable resources and leaves the recreated stack running.

Use a new isolated environment or the known empty exercise stack only. Verify ownership and confirm that no jobs or writers are active. The verifier reads the exact CloudFormation inventory and checks for S3 object versions and delete markers. It cannot detect every external writer or protect untracked tables added manually to the Glue database.

```bash
export AWS_PROFILE=rtiru-solirius AWS_REGION=eu-west-2 AWS_DEFAULT_REGION=eu-west-2
stack=fish-market-teardown
assembly=cdk.out/teardown
bash scripts/cdk.sh synth "$stack" --quiet --no-lookups --output "$assembly" \
  -c environment=teardown -c disposable=true
```

For the first deployment only, when the stack is absent, create the empty environment. For a repeat on the existing exercise stack, skip this initial deployment.

```bash
bash scripts/cdk.sh deploy "$stack" --app "$assembly" \
  --parameters BudgetEmail="${BUDGET_EMAIL:?Set the budget recipient}"
```

Inspect the inventory before confirming the destructive operation. Keep the same assembly for both deployments. The CDK prompt should name only the exercise stack.

```bash
python -m scripts.verify_teardown before &&
  bash scripts/cdk.sh destroy "$stack" --app "$assembly" &&
  python -m scripts.verify_teardown deleted
```

Only after the deleted check succeeds, recreate the infrastructure and compare the new inventory.

```bash
bash scripts/cdk.sh deploy "$stack" --app "$assembly" \
  --parameters BudgetEmail="${BUDGET_EMAIL:?Set the budget recipient}" &&
  python -m scripts.verify_teardown recreated
```

The [verifier](../scripts/verify_teardown.py) writes per-phase JSON under the ignored `output/teardown/` directory. It uses the original stack ARN for the deletion check because a recreated stack reuses its name. The deployed lake is empty. No sale records, review pages or Iceberg table contents are restored by infrastructure deployment.

## Retention boundaries

The [CDK entry point](../src/infra/app.py) accepts `disposable=true` only for prefix `fish-market` and environment `teardown`. This sets the bucket and Glue database deletion policies to `Delete`. There is no automatic bucket purge. Normal dev and demo continue to retain their buckets and Glue databases.

The shared `CDKToolkit` stack and its asset bucket, roles and repository remain available for future deployments. Its default CloudFormation execution role has administrator access. Restrict who can assume the deployment roles. CloudFormation also keeps historical stack events. These are outside the application resource count.
