"""Optionally seed a deployed SAM stack, then invoke both loaders."""

import argparse
import json
from datetime import date
from pathlib import Path

import boto3
from botocore.config import Config

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "raw/fish_market_sales.csv",
    "reference/stores.csv",
    "reference/fish_catalogue.json",
    "reference/price_list.json",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stack", default="fish-market-bronze")
    parser.add_argument("--region", default="eu-west-2")
    parser.add_argument(
        "--seed", action="store_true", help="Upload sample data to incoming/"
    )
    parser.add_argument(
        "--as-of", type=date.fromisoformat, help="Fixture review cutoff YYYY-MM-DD"
    )
    parser.add_argument(
        "--preview-api",
        action="store_true",
        help="Fetch the full API snapshot without advancing the watermark or writing bronze",
    )
    args = parser.parse_args()
    if args.preview_api and args.seed:
        parser.error("Use --preview-api after seeding the fixtures")
    session = boto3.Session(region_name=args.region)
    stack = session.client("cloudformation").describe_stacks(StackName=args.stack)[
        "Stacks"
    ][0]
    outputs = {o["OutputKey"]: o["OutputValue"] for o in stack["Outputs"]}
    params = {
        p["ParameterKey"]: p["ParameterValue"] for p in stack.get("Parameters", [])
    }
    hosted = bool(params.get("ApiBaseUrl"))
    if hosted and args.as_of:
        parser.error("--as-of applies only to the private mock")
    if args.seed:
        s3 = session.client("s3")
        paths = FILES if hosted else (*FILES, "raw/customer_reviews.jsonl")
        for path in paths:
            s3.upload_file(
                str(ROOT / "data" / path), outputs["LakeBucket"], "incoming/" + path
            )
            print(f"Uploaded incoming/{path}")

    client = session.client(
        "lambda", config=Config(read_timeout=320, retries={"total_max_attempts": 1})
    )
    functions = (
        ("ApiFunction",) if args.preview_api else ("FileFunction", "ApiFunction")
    )
    for function in functions:
        event = {"preview": True} if args.preview_api else {}
        if function == "ApiFunction" and args.as_of:
            event["as_of"] = args.as_of.isoformat()
        result = client.invoke(
            FunctionName=outputs[function], Payload=json.dumps(event).encode()
        )
        payload = json.load(result["Payload"])
        if result.get("FunctionError"):
            raise SystemExit(
                f"{function} failed: {payload.get('errorMessage', 'check CloudWatch logs')}"
            )
        print(json.dumps(payload, indent=2))
    print(f"Reports: s3://{outputs['LakeBucket']}/_metadata/run_reports/")


if __name__ == "__main__":
    main()
