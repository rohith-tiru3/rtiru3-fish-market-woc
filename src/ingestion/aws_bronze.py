"""AWS Lambda handlers for the file and API batches. See docs/aws-bronze.md."""

import base64
import hashlib
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

import boto3
import requests
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

if __package__:
    from .land_api import responses
    from .land_files import SOURCES, checksum, record_count
else:
    from land_api import responses
    from land_files import SOURCES, checksum, record_count

WATERMARK = "_metadata/watermarks/reviews.json"
API_DATASETS = ("fish", "prices", "reviews")


class Lake:
    def __init__(self):
        self.bucket = os.environ["LAKE_BUCKET"]
        self.s3 = boto3.client("s3")

    def read(self, key):
        return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def put(self, key, data, *, overwrite=False):
        # S3 verifies the SHA-256 during the upload.
        digest = base64.b64encode(hashlib.sha256(data).digest()).decode()
        self.s3.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ChecksumSHA256=digest,
            ContentType="application/json" if key.endswith(".json") else "text/csv",
            **({} if overwrite else {"IfNoneMatch": "*"}),
        )

    def save(self, key, obj, **kwargs):
        self.put(key, json.dumps(obj, indent=2).encode(), **kwargs)

    def history(self, source):
        pages = self.s3.get_paginator("list_objects_v2")
        for page in pages.paginate(
            Bucket=self.bucket, Prefix=f"_metadata/manifests/{source}/"
        ):
            for item in page.get("Contents", []):
                if item["Key"].endswith("/manifest.json"):
                    batch = json.loads(self.read(item["Key"]))
                    if batch["status"] == "SUCCESS":
                        yield batch


class GatewayAuth(requests.auth.AuthBase):
    def __init__(self):
        session = boto3.Session()
        self.credentials = session.get_credentials()
        self.region = session.region_name

    def __call__(self, request):
        # Sign only the configured API Gateway requests, including every retry.
        signed = AWSRequest(method=request.method, url=request.url)
        SigV4Auth(
            self.credentials.get_frozen_credentials(), "execute-api", self.region
        ).add_auth(signed)
        request.headers.update(signed.headers)
        return request


def inputs(lake, source, report, since, as_of):
    if source == "files":
        for relative in SOURCES:
            key = "incoming/" + relative
            data = lake.read(key)
            name = Path(relative)
            yield name.stem, key, name.name, data, record_count(name.name, data), None
        return

    external = os.environ.get("API_BASE_URL", "")
    base = (external or os.environ["GATEWAY_URL"]).rstrip("/")
    if not base.startswith("https://"):
        raise ValueError("API_BASE_URL must use HTTPS")
    if external and as_of:
        raise ValueError("as_of is for the mock API only")
    with requests.Session() as http:
        if not external:
            http.auth = GatewayAuth()
            http.max_redirects = 0
        if report.get("retry_demo"):
            if external:
                raise ValueError("Retry demo requires the private mock")
            http.params["retry_demo"] = "503"
        if as_of:
            http.params["until"] = (
                datetime.strptime(as_of, "%Y-%m-%d").date().isoformat() + "T23:59:59"
            )
        for dataset, url, name, data, rows in responses(http, base, since, report):
            if as_of and dataset == "reviews":
                url += "&until=" + http.params["until"]
            latest = None
            if dataset == "reviews":
                if not rows:
                    continue
                for row in rows:
                    stamp = row["posted_at"]
                    datetime.fromisoformat(stamp)
                    if since and stamp <= since:
                        raise ValueError("Review outside incremental window")
                    latest = max(latest or "", stamp)
            yield dataset, url, name, data, len(rows), latest


def origin_key(url):
    # Keep the previous fixture identity when switching to the live gateway.
    if url.startswith("fixture://mock/") or url.startswith(
        os.environ.get("GATEWAY_URL", "unused") + "/"
    ):
        return "mock:" + urlsplit(url).path
    return url


def ingest(lake, source, report, as_of, verify_only):
    previous = {}
    mark = None
    for batch in lake.history(source):
        for entry in batch["files"]:
            previous[origin_key(entry["origin"]), entry["sha256"]] = entry[
                "destination"
            ]
        stamp = batch.get("reviews_max_posted_at")
        if stamp and (not mark or stamp > mark["posted_at"]):
            mark = {"posted_at": stamp, "batch_id": batch["batch_id"]}

    # Recover a missing/stale checkpoint after a manifest commit.
    if mark and not verify_only:
        if lake.s3.list_objects_v2(Bucket=lake.bucket, Prefix=WATERMARK).get(
            "Contents"
        ):
            saved = json.loads(lake.read(WATERMARK))
        else:
            saved = None
        if saved != mark:
            lake.save(WATERMARK, mark, overwrite=True)
    since = mark["posted_at"] if mark and not verify_only else None
    batch_id = report["batch_id"]
    partition = f"ingest_date={report['logical_date']}/batch_id={batch_id}"
    pending = []
    latest = None
    for dataset, origin, name, data, count, stamp in inputs(
        lake, source, report, since, as_of
    ):
        report["records_read"][dataset] += count
        if verify_only:
            continue
        digest = checksum(data)
        existing = previous.get((origin_key(origin), digest))
        if existing:
            if checksum(lake.read(existing)) != digest:
                raise ValueError(f"Checksum mismatch: {existing}")
            continue
        if stamp:
            latest = max(latest or "", stamp)
        entry = {
            "dataset": dataset,
            "origin": origin,
            "source_file": name,
            "destination": f"bronze/{source}/{dataset}/{partition}/{name}",
            "batch_id": batch_id,
            "sha256": digest,
            "record_count": count,
            "ingested_at": datetime.now(timezone.utc).isoformat(),
        }
        pending.append((entry, data))

    if verify_only:
        report["status"] = "PREVIEW"
        return
    if not pending:
        report["status"] = "NO_CHANGE"
        return
    for entry, data in pending:
        lake.put(entry["destination"], data)
    manifest = {
        "source_type": source,
        "status": "SUCCESS",
        "batch_id": batch_id,
        "started_at": report["started_at"],
        "logical_date": report["logical_date"],
        "retries": report["retries"],
        "reviews_since": since,
        "reviews_max_posted_at": latest,
        "files": [entry for entry, _ in pending],
    }
    key = f"_metadata/manifests/{source}/{partition}/manifest.json"
    lake.save(key, manifest)
    report["manifest"] = key
    for entry, _ in pending:
        report["records_loaded"][entry["dataset"]] += entry["record_count"]
    if latest:
        lake.save(
            WATERMARK, {"batch_id": batch_id, "posted_at": latest}, overwrite=True
        )
    report["status"] = "SUCCESS"


def run(source, as_of=None, verify_only=False, retry_demo=False, logical_date=None):
    started = monotonic()
    now = datetime.now(timezone.utc)
    if logical_date is None:
        logical_date = now.date().isoformat()
    if (
        not isinstance(logical_date, str)
        or date.fromisoformat(logical_date).isoformat() != logical_date
    ):
        raise ValueError("Expected logical_date in YYYY-MM-DD format")
    lake = Lake()
    datasets = API_DATASETS if source == "api" else [Path(s).stem for s in SOURCES]
    batch_id = str(uuid4())
    report = {
        "batch_id": batch_id,
        "source_type": source,
        "status": "FAILED",
        "started_at": now.isoformat(),
        "logical_date": logical_date,
        "retries": 0,
        "records_read": dict.fromkeys(datasets, 0),
        "records_loaded": dict.fromkeys(datasets, 0),
    }
    if retry_demo:
        report["retry_demo"] = True
    try:
        ingest(lake, source, report, as_of, verify_only)
    finally:
        report["duration_seconds"] = round(monotonic() - started, 6)
        print(json.dumps(report))
        lake.save(f"_metadata/run_reports/{source}/{batch_id}.json", report)
    return report


def files_handler(event, context):
    return run("files", logical_date=event.get("logical_date"))


def api_handler(event, context):
    return run(
        "api",
        event.get("as_of"),
        event.get("preview") is True,
        event.get("retry_demo") is True,
        logical_date=event.get("logical_date"),
    )
