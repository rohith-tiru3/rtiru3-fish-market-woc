#!/usr/bin/env bash
# Run from any directory. Only deploy the application once the change set is confirmed.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${AWS_PROFILE:?Set AWS_PROFILE to the authorised training profile}"
export AWS_REGION=eu-west-2 AWS_DEFAULT_REGION=eu-west-2 AWS_PAGER=""
export PATH="$PWD/.venv-aws/bin:$HOME/.local/bin:$PATH"
aws sts get-caller-identity --profile "$AWS_PROFILE" --query '[Account,Arn]' --output text
sam validate --lint --template-file template.yaml --region "$AWS_REGION"
sam build --template-file template.yaml
artifacts=(--resolve-s3)
if [[ -n "${SAM_ARTIFACT_BUCKET:-}" ]]; then
    artifacts=(--s3-bucket "$SAM_ARTIFACT_BUCKET" --s3-prefix fish-market-bronze)
fi
sam deploy --template-file .aws-sam/build/template.yaml \
    --profile "$AWS_PROFILE" --region "$AWS_REGION" --stack-name fish-market-bronze \
    "${artifacts[@]}" --capabilities CAPABILITY_IAM --confirm-changeset \
    --no-fail-on-empty-changeset

# The on-demand workflow reads one self-contained Python shell script.
python3 scripts/package_glue.py
bucket=$(aws cloudformation describe-stacks --stack-name fish-market-bronze \
    --query "Stacks[0].Outputs[?OutputKey=='LakeBucket'].OutputValue | [0]" --output text)
aws s3 cp .aws-sam/glue_job.py "s3://${bucket}/_artifacts/glue/glue_job.py"
