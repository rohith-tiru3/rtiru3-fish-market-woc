#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.venv/cdk/bin:$PATH"
export JSII_RUNTIME_PACKAGE_CACHE_ROOT="$PWD/.cdk-build/jsii"
exec .venv/cdk/node_modules/.bin/cdk "$@"
