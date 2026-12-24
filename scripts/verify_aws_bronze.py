"""Check the deployed training stack against the local fixtures without writing to S3."""

import hashlib
import json
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]


def verify(s3, bucket):
    def keys(prefix):
        pages = s3.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix=prefix
        )
        return {item["Key"] for page in pages for item in page.get("Contents", [])}

    def read(key):
        return s3.get_object(Bucket=bucket, Key=key)["Body"].read()

    committed = set()
    reviews = {}
    datasets = set()
    for key in keys("_metadata/manifests/"):
        batch = json.loads(read(key))
        if batch["status"] != "SUCCESS":
            continue
        for entry in batch["files"]:
            dest = entry["destination"]
            data = read(dest)
            if dest in committed or hashlib.sha256(data).hexdigest() != entry["sha256"]:
                raise ValueError(f"Duplicate destination or checksum mismatch: {dest}")
            committed.add(dest)
            dataset = entry["dataset"]
            datasets.add(dataset)
            if batch["source_type"] == "files":
                expected = ROOT / "data" / entry["origin"].removeprefix("incoming/")
                if data != expected.read_bytes():
                    raise ValueError(f"File differs from training source: {dest}")
                continue
            records = json.loads(data)["data"]
            if len(records) != entry["record_count"]:
                raise ValueError(f"Incorrect count: {dest}")
            if dataset == "reviews":
                for row in records:
                    if row["review_id"] in reviews:
                        raise ValueError("Duplicate review ID")
                    reviews[row["review_id"]] = row
            else:
                source = {"fish": "fish_catalogue", "prices": "price_list"}[dataset]
                expected = ROOT / "data" / "reference" / f"{source}.json"
                if records != json.loads(expected.read_text()):
                    raise ValueError(f"Reference mismatch: {dataset}")

    if committed != keys("bronze/") or datasets != {
        "fish_market_sales",
        "customer_reviews",
        "stores",
        "fish_catalogue",
        "price_list",
        "fish",
        "prices",
        "reviews",
    }:
        raise ValueError("Missing datasets or uncommitted objects")
    source = ROOT / "data/raw/customer_reviews.jsonl"
    rows = [json.loads(line) for line in source.read_text().splitlines()]
    if reviews != {row["review_id"]: row for row in rows}:
        raise ValueError("Review data differs from the full training snapshot")
    watermark = json.loads(read("_metadata/watermarks/reviews.json"))["posted_at"]
    if watermark != max(row["posted_at"] for row in rows):
        raise ValueError("Incorrect review watermark")
    return {"objects": len(committed), "reviews": len(reviews), "watermark": watermark}


if __name__ == "__main__":
    session = boto3.Session(region_name="eu-west-2")
    stack = session.client("cloudformation").describe_stacks(
        StackName="fish-market-bronze"
    )["Stacks"][0]
    bucket = next(
        o["OutputValue"] for o in stack["Outputs"] if o["OutputKey"] == "LakeBucket"
    )
    print(verify(session.client("s3"), bucket))
