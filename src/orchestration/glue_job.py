"""Glue Python shell entry point. The deployment bundles the project modules."""

import argparse
import hashlib
import json
import sys
import tempfile
import time
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

import boto3
from botocore.config import Config


def logical_date_for(glue, workflow, run_id):
    """Use the same workflow clock for parallel jobs and delayed retries."""
    run = glue.get_workflow_run(Name=workflow, RunId=run_id, IncludeGraph=False)["Run"]
    props = run.get("WorkflowRunProperties", {})
    if "logical_date" in props:
        value = props["logical_date"]
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError("Expected logical_date in YYYY-MM-DD format")
        return value
    # Map the London start date into the two fixture years, preserving leap days.
    day = run["StartedOn"].astimezone(ZoneInfo("Europe/London")).date()
    return day.replace(year=2024 + day.year % 2).isoformat()


class Run:
    def __init__(self, s3, bucket, run_id, folder, logical_date):
        self.s3 = s3
        self.bucket = bucket
        self.id = run_id
        self.folder = folder
        self.logical_date = logical_date
        partition = f"logical_date={logical_date}/{run_id}"
        self.metadata = f"_metadata/workflow/{run_id}"
        self.silver = f"silver/sales/workflow/{partition}"
        self.gold = f"gold/workflow/{partition}/market.duckdb"

    def read(self, key):
        return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def write(self, key, data):
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=data)

    def result(self, stage):
        result = json.loads(self.read(f"{self.metadata}/{stage}.json"))
        if result["logical_date"] != self.logical_date:
            raise ValueError(f"Logical date mismatch for {stage}")
        return result

    def save(self, stage, result):
        result = {**result, "logical_date": self.logical_date}
        self.write(f"{self.metadata}/{stage}.json", json.dumps(result).encode())
        print(json.dumps({"stage": stage, "run_id": self.id, **result}))

    def ingest_api(self, client, function, glue, workflow, delay):
        # Run properties survive Glue retries and are isolated to this workflow run.
        key = {"Name": workflow, "RunId": self.id}
        props = glue.get_workflow_run_properties(**key)["RunProperties"]
        attempt = int(props.get("api_attempt", "0")) + 1
        demo = attempt == 1 and props.get("retry_demo") == "true"
        glue.put_workflow_run_properties(
            **key, RunProperties={"api_attempt": str(attempt)}
        )
        if attempt > 1:
            print(f"ingest_api retry {attempt - 1}: waiting {delay}s", flush=True)
            time.sleep(delay)
        print(f"ingest_api attempt {attempt}, retry_demo={demo}", flush=True)
        self.ingest("ingest_api", client, function, attempt, demo)

    def ingest(self, stage, client, function, attempt=1, demo=False):
        event = {"logical_date": self.logical_date}
        if demo:
            event["retry_demo"] = True
        response = client.invoke(
            FunctionName=function,
            InvocationType="RequestResponse",
            Payload=json.dumps(event).encode(),
        )
        if response.get("FunctionError") or response["StatusCode"] != 200:
            # Report only the error category. Lambda payloads may contain request URLs.
            detail = ""
            if response.get("Payload"):
                failure = json.load(response["Payload"])
                if "503" in failure.get("errorMessage", ""):
                    detail = " (HTTP 503)"
            raise RuntimeError(
                f"{stage} Lambda invocation failed{detail}, attempt {attempt}"
            )
        report = json.load(response["Payload"])
        if report.get("logical_date") != self.logical_date:
            raise ValueError(f"{stage} did not honour the workflow date")
        if report["status"] not in ("SUCCESS", "NO_CHANGE"):
            raise RuntimeError(f"{stage} returned {report['status']}")
        if stage == "ingest_api":
            report["task_attempts"] = attempt
            report["task_retries"] = attempt - 1
        self.save(stage, report)

    def download_bronze(self):
        review_rows = 0
        # Reconstruct the local manifest layout, including historic incremental review pages.
        pages = self.s3.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix="_metadata/manifests/"
        )
        for page in pages:
            for obj in page.get("Contents", []):
                key = obj["Key"]
                if not key.endswith("/manifest.json") or ".." in Path(key).parts:
                    continue
                batch = json.loads(self.read(key))
                if batch["status"] != "SUCCESS":
                    continue
                for entry in batch["files"]:
                    source = batch["source_type"]
                    if source == "api" and entry["dataset"] != "reviews":
                        continue
                    if source == "api":
                        review_rows += entry["record_count"]
                    path = entry["destination"]
                    if (
                        not path.startswith(f"bronze/{source}/")
                        or ".." in Path(path).parts
                    ):
                        raise ValueError("Invalid bronze path")
                    target = self.folder / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(self.read(path))
                manifest = self.folder / key
                manifest.parent.mkdir(parents=True, exist_ok=True)
                manifest.write_text(json.dumps(batch))
        return review_rows

    def bronze_to_silver(self):
        import duckdb
        from src.transformation.gold import latest_reviews
        from src.transformation.silver_sales import bronze_files, build

        review_rows = self.download_bronze()
        files, expected = bronze_files(self.folder)
        reviews = latest_reviews(self.folder)
        database = self.folder / "sales.duckdb"
        with duckdb.connect(str(database)) as db:
            counts = build(db, files, expected=expected)
        self.write(f"{self.silver}/sales.duckdb", database.read_bytes())
        self.write(f"{self.silver}/reviews.json", json.dumps(reviews).encode())
        for name in ("fish_catalogue", "price_list", "stores"):
            self.write(f"{self.silver}/{files[name].name}", files[name].read_bytes())
        self.save(
            "bronze_to_silver",
            {
                "source_lines": expected,
                "source_reviews": review_rows,
                **counts,
                "reviews": len(reviews),
            },
        )

    def silver_to_gold(self):
        import duckdb
        from src.transformation.gold import publish

        database = self.folder / "sales.duckdb"
        database.write_bytes(self.read(f"{self.silver}/sales.duckdb"))
        target = self.folder / "market.duckdb"
        reviews = json.loads(self.read(f"{self.silver}/reviews.json"))
        with duckdb.connect(str(database)) as db:
            for name in ("fish_catalogue.json", "price_list.json", "stores.csv"):
                path = self.folder / name
                path.write_bytes(self.read(f"{self.silver}/{name}"))
                db.execute(f"SET VARIABLE {path.stem} = ?", [str(path)])
            counts = publish(db, reviews, target)
        data = target.read_bytes()
        self.write(self.gold, data)
        self.save(
            "silver_to_gold",
            {"rows": counts, "sha256": hashlib.sha256(data).hexdigest()},
        )

    def run_tests(self):
        import duckdb
        from src.quality.gold import gold_checks

        data = self.read(self.gold)
        digest = hashlib.sha256(data).hexdigest()
        if digest != self.result("silver_to_gold")["sha256"]:
            raise ValueError("Gold checksum mismatch")
        path = self.folder / "market.duckdb"
        path.write_bytes(data)
        silver = self.result("bronze_to_silver")
        with duckdb.connect(str(path), read_only=True) as db:
            checks = list(gold_checks(db))
            for source, fact in (("sales", "fact_sales"), ("reviews", "fact_reviews")):
                rows = db.execute(f"SELECT count(*) FROM gold.{fact}").fetchone()[0]
                checks.append(
                    None if rows == silver[source] else f"Count mismatch for {fact}"
                )
            revenue = db.execute(
                "SELECT sum(line_total_gbp) FROM gold.fact_sales"
            ).fetchone()[0]
        failures = [message for message in checks if message]
        self.save(
            "run_tests",
            {
                "status": "FAILED" if failures else "PASSED",
                "sha256": digest,
                "net_sales_gbp": str(revenue),
                "passed": len(checks) - len(failures),
                "failed": len(failures),
                "failures": failures,
            },
        )
        if failures:
            raise ValueError("Gold validation failed\n" + "\n".join(failures))

    def publish_report(self):
        stages = {
            name: self.result(name)
            for name in (
                "ingest_files",
                "ingest_api",
                "bronze_to_silver",
                "silver_to_gold",
                "run_tests",
            )
        }
        tests = stages["run_tests"]
        if (
            tests["status"] != "PASSED"
            or tests["failed"] != 0
            or tests["sha256"] != stages["silver_to_gold"]["sha256"]
        ):
            raise ValueError("Gold has not passed validation")
        started = min(
            datetime.fromisoformat(stages[name]["started_at"])
            for name in ("ingest_files", "ingest_api")
        )
        elapsed = datetime.now(timezone.utc) - started
        silver = stages["bronze_to_silver"]
        summary = {
            "rows": {
                "bronze": {
                    "sales": silver["source_lines"],
                    "reviews": silver["source_reviews"],
                },
                "silver": {
                    k: silver[k]
                    for k in ("sales", "sales_duplicates", "sales_rejected", "reviews")
                },
                "gold": stages["silver_to_gold"]["rows"],
            },
            "tests": {"passed": tests["passed"], "failed": tests["failed"]},
            "duration_seconds": round(elapsed.total_seconds(), 2),
        }
        report = {
            "summary": summary,
            "workflow_run_id": self.id,
            "logical_date": self.logical_date,
            "gold_key": self.gold,
            "duration_seconds": summary["duration_seconds"],
            **stages,
        }
        self.write(
            f"_metadata/run_reports/workflow/{self.id}.json",
            json.dumps(report).encode(),
        )
        print(json.dumps(report))


def main():
    parser = argparse.ArgumentParser()
    for key in ("WORKFLOW_RUN_ID", "bucket", "stage", "workflow"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--function")
    parser.add_argument("--retry_delay", type=int, default=15)
    args, _ = parser.parse_known_args()
    logical_date = None
    try:
        glue = boto3.client("glue")
        logical_date = logical_date_for(glue, args.workflow, args.WORKFLOW_RUN_ID)
        execute_stage(args, glue, logical_date)
    except Exception as error:
        # Do not copy exception messages, request URLs or source records into alerts.
        alert = {
            "event": "glue_task_failed",
            "severity": "ERROR",
            "status": "FAILED",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "workflow": args.workflow,
            "workflow_run_id": args.WORKFLOW_RUN_ID,
            "stage": args.stage,
            "logical_date": logical_date,
            "error_type": type(error).__name__,
        }
        print(json.dumps(alert), file=sys.stderr, flush=True)
        raise


def execute_stage(args, glue, logical_date):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        print(
            f"{args.stage} run={args.WORKFLOW_RUN_ID} logical_date={logical_date}",
            flush=True,
        )
        run = Run(
            boto3.client("s3"), args.bucket, args.WORKFLOW_RUN_ID, folder, logical_date
        )
        if args.stage in ("ingest_files", "ingest_api"):
            client = boto3.client(
                "lambda",
                config=Config(read_timeout=310, retries={"total_max_attempts": 1}),
            )
            if args.stage == "ingest_api":
                run.ingest_api(
                    client,
                    args.function,
                    glue,
                    args.workflow,
                    args.retry_delay,
                )
            else:
                run.ingest(args.stage, client, args.function)
            return
        if args.stage in ("bronze_to_silver", "silver_to_gold", "run_tests"):
            # The packaging script embeds the exact Python and SQL sources for this release.
            for name, text in SOURCES.items():
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
            sys.path.insert(0, str(folder))
        stages = {
            name: getattr(run, name)
            for name in (
                "bronze_to_silver",
                "silver_to_gold",
                "run_tests",
                "publish_report",
            )
        }
        stages[args.stage]()


SOURCES = {}

if __name__ == "__main__":
    main()
