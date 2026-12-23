"""IAM-protected HTTP API v2 Lambda proxy for the fish market fixtures."""

import json
import os
import random
from datetime import date

import boto3

FIXTURES = {
    "fish": "reference/fish_catalogue.json",
    "prices": "reference/price_list.json",
    "reviews": "raw/customer_reviews.jsonl",
}


def reply(status, body):
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(body, indent=2),
    }


def handler(event, context):
    caller = (
        event["requestContext"].get("authorizer", {}).get("iam", {}).get("userArn", "")
    )
    if not caller.startswith(os.environ["LOADER_ARN_PREFIX"]):
        return reply(403, {"error": "Forbidden"})
    endpoint = event["rawPath"].lstrip("/")
    if endpoint == "health":
        return reply(200, {"status": "ok"})
    if endpoint not in FIXTURES:
        return reply(404, {"error": "Unknown endpoint"})
    params = event.get("queryStringParameters") or {}
    if params.get("retry_demo") == "503" or random.random() < float(
        os.environ.get("FAILURE_RATE", "0.05")
    ):
        return reply(503, {"error": "Service temporarily unavailable, please retry"})

    raw = (
        boto3.client("s3")
        .get_object(
            Bucket=os.environ["LAKE_BUCKET"], Key="incoming/" + FIXTURES[endpoint]
        )["Body"]
        .read()
    )
    if endpoint == "reviews":
        try:
            page = max(1, int(params.get("page", 1)))
            size = min(500, max(1, int(params.get("page_size", 100))))
        except ValueError:
            return reply(400, {"error": "page and page_size must be integers"})
        rows = [
            r
            for r in map(json.loads, raw.splitlines())
            if params.get("since", "") < r["posted_at"] <= params.get("until", "9999")
        ]
        start = (page - 1) * size
        return reply(
            200,
            {
                "page": page,
                "page_size": size,
                "total": len(rows),
                "next_page": page + 1 if start + size < len(rows) else None,
                "data": rows[start : start + size],
            },
        )
    rows = json.loads(raw)
    if endpoint == "prices" and "date" in params:
        try:
            day = date.fromisoformat(params["date"]).isoformat()
        except ValueError:
            return reply(400, {"error": "date must be YYYY-MM-DD"})
        rows = [r for r in rows if r["valid_from"] <= day <= (r["valid_to"] or "9999")]
        return reply(200, {"date": day, "data": rows})
    return reply(200, {"data": rows})
