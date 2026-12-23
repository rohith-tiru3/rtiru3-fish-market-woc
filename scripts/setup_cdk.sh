#!/usr/bin/env bash
# Prepare the CDK CLI, synthesis environment and Linux Lambda dependencies.
set -euo pipefail
cd "$(dirname "$0")/.."
python3.13 -m venv .venv/cdk
.venv/cdk/bin/python -m pip install -r requirements-cdk.txt
npm install --prefix .venv/cdk --no-audit --no-fund --save-exact aws-cdk@2.1152.0
mkdir -p .cdk-build
deps=$(mktemp -d .cdk-build/packages.XXXXXXXX)
.venv/cdk/bin/python -m pip install --only-binary=:all: --platform manylinux2014_x86_64 \
  --implementation cp --python-version 3.13 --no-compile --target "$deps/python" \
  -r src/ingestion/requirements.txt -c src/infra/lambda-constraints.txt
printf '%s\n' "$deps" > .cdk-build/dependencies
