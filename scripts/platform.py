"""Select one CDK environment for synthesis, review or deployment."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.infra.target import stack_name

ROOT = Path(__file__).resolve().parents[1]


def main():
    defaults = json.loads((ROOT / "cdk.json").read_text())["context"]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("synth", "diff", "deploy"))
    parser.add_argument("environment", nargs="?", default=defaults["environment"])
    parser.add_argument("--prefix", default=defaults["prefix"])
    parser.add_argument("--region", default=defaults["region"])
    parser.add_argument(
        "--profile", help="Use this AWS profile instead of the current session"
    )
    parser.add_argument("--output", type=Path, help="Local CDK assembly directory")
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="Deploy a reviewed revision without CDK approval prompts",
    )
    args = parser.parse_args()
    if args.non_interactive and args.action != "deploy":
        parser.error("--non-interactive requires deploy")
    try:
        name = stack_name(args.prefix, args.environment, args.region)
    except ValueError as exc:
        parser.error(str(exc))
    context = {
        "prefix": args.prefix,
        "region": args.region,
        "environment": args.environment,
    }
    output = args.output or ROOT / "cdk.out" / args.region / name
    command = [
        "bash",
        "scripts/cdk.sh",
        args.action,
        name,
        "--output",
        str(output.resolve()),
    ]
    for key, value in context.items():
        command.extend(["-c", f"{key}={value}"])
    if args.action == "synth":
        command.extend(["--no-lookups", "--quiet"])
    elif args.action == "deploy":
        if args.non_interactive:
            command.extend(["--require-approval", "never"])
        email = os.getenv("BUDGET_EMAIL")
        if not email:
            parser.error("Set BUDGET_EMAIL before deployment")
        command.extend(["--parameters", f"BudgetEmail={email}"])
        if os.getenv("BUDGET_USD"):
            command.extend(["--parameters", "BudgetUSD=" + os.environ["BUDGET_USD"]])
    env = dict(os.environ, AWS_REGION=args.region, AWS_DEFAULT_REGION=args.region)
    if args.profile:
        env["AWS_PROFILE"] = args.profile
    print(f"{args.action} {name} in {args.region} (assembly {output})", flush=True)
    return subprocess.run(command, cwd=ROOT, env=env).returncode


if __name__ == "__main__":
    raise SystemExit(main())
