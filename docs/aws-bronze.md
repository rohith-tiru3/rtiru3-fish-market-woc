# Run bronze ingestion on AWS

The [SAM template](../template.yaml) creates a private, versioned S3 bucket, three Python 3.13 Lambda functions with separate roles, an IAM-protected API Gateway HTTP API, and CloudWatch log groups with 14-day retention. Run the loaders on demand. The HTTPS address is internet-reachable. API Gateway requires AWS IAM authentication, and the mock Lambda checks the ingestion role before reading any source data. There is no automatic schedule or S3 trigger. The default region in the helper is London (`eu-west-2`).

| Function | Input | Output |
|---|---|---|
| FileLoader | Five incoming CSV, JSON and JSONL files | Original bytes under `bronze/files/<dataset>/` |
| MockApi | Three read-only S3 fixtures | JSON responses through API Gateway |
| ApiLoader | Signed HTTPS requests to API Gateway or an optional external API | Response bytes under `bronze/api/{fish,prices,reviews}/` |

Both use `ingest_date=YYYY-MM-DD/batch_id=<uuid>/` partitions. The stack keeps the same logical layout as the local lake, with separate manifest and report prefixes per loader to restrict each role's access. It leaves local data, existing AWS resources and the streaming exercise outside the ingestion scope.

## Deploy

Use an AWS training account with an authenticated AWS CLI profile, SAM CLI, and Python 3.13. The deploying role needs CloudFormation, IAM role creation and passing, API Gateway, Lambda, CloudWatch Logs and S3 permissions. The template reserves one concurrent execution per function to prevent overlapping writers. Check available regional concurrency before deploying in a restricted training account. AWS usage can incur charges.

Run from the repository root. Confirm the account and review the SAM change set before creating resources.

```bash
export AWS_PROFILE=rtiru-solirius
export PATH="$HOME/.local/bin:$PATH"
python3.13 -m venv .venv-aws
.venv-aws/bin/python -m pip install aws-sam-cli 'botocore[crt]' -r src/ingestion/requirements.txt
bash scripts/deploy_aws_bronze.sh
```

The [deployment script](../scripts/deploy_aws_bronze.sh) prints the caller identity, validates and builds all three functions, then requests confirmation of the CloudFormation change set. It uses the selected profile and London region. Keep the profile exported when running the Python helper.

### Deployment access request

If the training profile authenticates but SAM receives AccessDenied, ask the account administrator for an authorised deployment role or scoped permissions for these operations in `eu-west-2`.

- For SAM's managed artifact stack `aws-sam-cli-managed-default`, allow `cloudformation:GetTemplate` and `cloudformation:DescribeStackResource`, plus management of that stack if it must be created. Alternatively set `SAM_ARTIFACT_BUCKET` to an existing approved deployment bucket. The deployer needs permission to upload and read the build artifacts.
- For `fish-market-bronze`, allow `cloudformation:DescribeStacks` and the stack and change-set operations required to deploy and inspect [template.yaml](../template.yaml). An existing artifact bucket does not remove this requirement.
- The CloudFormation execution identity needs permission to provision the bucket, bucket policy, API Gateway HTTP API, Lambda functions and log groups, and to create and pass the three Lambda execution roles. The runner needs separate access as described below. No account-wide bucket or function listing is used by the deployment script.

## Seed, run and replay

The [runner](../scripts/run_aws_bronze.py) reads the stack outputs, uploads sample data only with `--seed`, invokes the functions synchronously and prints each report. Its AWS identity needs permission to describe the stack, invoke both functions and write the incoming objects when seeding. The seed option uploads all five original files, including the reviews JSONL in both API modes. It does not upload your local lake or its existing checkpoints.

```bash
.venv-aws/bin/python scripts/run_aws_bronze.py --seed
.venv-aws/bin/python scripts/run_aws_bronze.py
```

Expect 18,837 file records and 1,829 API records on an empty lake. The two sources intentionally overlap for fish, prices and reviews. The 25 bronze objects comprise five files, two reference responses and 18 review pages. On unchanged input both functions return `NO_CHANGE` with zero newly loaded records. Each invocation still gets its own report.

To test incremental loading **instead of the initial full load**, use the following sequence on a new stack. A date cutoff cannot move an existing watermark backwards.

```bash
.venv-aws/bin/python scripts/run_aws_bronze.py --seed --as-of 2025-06-30
.venv-aws/bin/python scripts/run_aws_bronze.py --as-of 2025-12-31
.venv-aws/bin/python scripts/run_aws_bronze.py
```

The supplied fixtures yield 1,353 reviews, then 447, then zero. The mock uses the review cutoff as an inclusive end-of-day filter.

## Mock API over HTTPS

```mermaid
flowchart LR
    Loader[ApiLoader Lambda] -->|Signed HTTPS GET| Gateway[API Gateway]
    Gateway --> Mock[MockApi Lambda]
    Mock -->|Read fixtures| Incoming[S3 incoming]
    Loader -->|Commit responses| Bronze[S3 bronze]
    Loader --> Metadata[S3 manifests and watermarks]
```

The [mock Lambda](../src/ingestion/mock_gateway.py) serves the local server's response format from the three S3 fixtures. It supports `/fish`, `/prices?date=YYYY-MM-DD`, `/reviews?page=1&page_size=100` with optional `since` and `until`, and `/health`. The loader signs requests using its own temporary AWS credentials. Unsigned browser requests are denied. The mock injects HTTP 503 on 5% of data requests by default, configurable using the stack parameter `MockFailureRate`. HTTP 503 and network errors trigger up to five attempts with 1, 2, 4 and 8 second delays.

To exercise all pages after the watermark has caught up, invoke the loader in preview mode. It writes only a run report and logs. This does not replace previously committed review responses.

```bash
.venv-aws/bin/python scripts/run_aws_bronze.py --preview-api
```

A compatible external HTTPS endpoint can be selected with the stack parameter `ApiBaseUrl`. Use a separate stack for another source. External requests do not receive the loader's AWS credentials. For the built-in API, identical reference responses from the previous in-process mock are recognised by path and checksum.

## Verify and recover

After loading the complete training snapshot, run `.venv-aws/bin/python scripts/verify_aws_bronze.py` with the same profile. This read-only [verifier](../scripts/verify_aws_bronze.py) checks the London stack's bronze inventory against the manifests, validates SHA-256 checksums, compares records to the local training files and checks the review watermark. It requires S3 list and read access. Use it with the default stack name and unmodified training fixtures.

On 23 December 2026 the live London stack loaded 17,037 file records and 1,829 private mock API records. Both functions returned `NO_CHANGE` on replay. Verification found 24 committed bronze objects, 1,800 unique reviews, a watermark of `2025-12-31T19:25:00` and four run reports across both runs.

```bash
BUCKET=$(aws cloudformation describe-stacks --region eu-west-2 \
  --stack-name fish-market-bronze \
  --query "Stacks[0].Outputs[?OutputKey=='LakeBucket'].OutputValue" --output text)
aws s3 ls "s3://$BUCKET/bronze/" --recursive --summarize
aws s3 ls "s3://$BUCKET/_metadata/run_reports/" --recursive
aws s3 cp "s3://$BUCKET/_metadata/watermarks/reviews.json" -
```

- Reports contain the batch ID, records read and committed per source, application retries, seconds elapsed and status. The same JSON is printed to CloudWatch. Inspect CloudWatch for hard timeouts or report-write failures.
- Only read objects listed in successful manifests under `_metadata/manifests/<source>/`. The loader verifies SHA-256 on upload and skips prior committed source/checksum pairs. An interrupted multi-object upload may leave uncommitted objects. They are ignored on replay and should be reviewed separately.
- The reviews cutoff is exclusive and stays fixed across pages. A failed fetch leaves the previous cutoff intact. A checkpoint failure after manifest publication is repaired on the next invocation. Late arrivals at or before the cutoff need a separate backfill.
- This design buffers the small training batch in memory and scans prior manifests. For larger feeds, use staged uploads and an indexed ingestion ledger.

## Test locally and retire resources

```bash
.venv-aws/bin/python -m pip install -r requirements-aws-test.txt
.venv-aws/bin/python -m unittest discover -s tests
```

The AWS tests use Moto, which simulates S3. They do not verify live IAM permissions or regional quotas. When finished, `sam delete --stack-name fish-market-bronze --region eu-west-2` removes the stack. The versioned lake bucket is retained deliberately. Its current and older object versions continue to use storage until separately removed.
