#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Keep deployments inside CloudFormation's stack update lifecycle.
for option in "$@"; do
  case "$option" in
    --hotswap|--hotswap=*|--hotswap-fallback|--hotswap-fallback=*|watch|--watch|--watch=*)
      echo "Use a standard CDK deployment so CloudFormation tracks every update." >&2
      exit 2
      ;;
  esac
done
export PATH="$PWD/.venv/cdk/bin:$PATH"
export JSII_RUNTIME_PACKAGE_CACHE_ROOT="$PWD/.cdk-build/jsii"
exec .venv/cdk/node_modules/.bin/cdk "$@"
