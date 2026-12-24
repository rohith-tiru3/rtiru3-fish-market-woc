"""Replay a logical date range in Glue and compare each snapshot with a normal run."""

import argparse
import hashlib
import json
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import boto3
import duckdb
from botocore.config import Config

STAGES = (
    "ingest_files",
    "ingest_api",
    "bronze_to_silver",
    "silver_to_gold",
    "run_tests",
)
SILVER = ("sales", "sales_duplicates", "sales_rejected", "fish_aliases")


def dates(start, end):
    if end < start or end >= datetime.now(timezone.utc).date():
        raise ValueError("Use an inclusive, ordered range of past dates")
    return [
        (start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)
    ]


def compare_tables(before, after, schema, tables):
    """Return missing and extra row counts, including duplicate occurrences."""
    differences = {}
    with duckdb.connect() as db:
        for alias, path in (("baseline", before), ("replay", after)):
            escaped = str(path).replace("'", "''")
            db.execute(f"ATTACH '{escaped}' AS {alias} (READ_ONLY)")
        for table in tables:
            projection = "* EXCLUDE (rejected_at)" if table == "sales_rejected" else "*"
            left, right = [
                f"SELECT {projection} FROM {alias}.{schema}.{table}"
                for alias in ("baseline", "replay")
            ]
            if (
                db.execute("DESCRIBE " + left).fetchall()
                != db.execute("DESCRIBE " + right).fetchall()
            ):
                raise ValueError(f"Schema mismatch for {schema}.{table}")
            differences[f"{schema}.{table}"] = [
                db.execute(f"SELECT count(*) FROM ({a} EXCEPT ALL {b})").fetchone()[0]
                for a, b in ((left, right), (right, left))
            ]
    return differences


def compare(before, after):
    from src.quality.gold import PRIMARY_KEYS, validate_gold

    differences = compare_tables(
        before / "market.duckdb", after / "market.duckdb", "gold", PRIMARY_KEYS
    )
    differences.update(
        compare_tables(
            before / "sales.duckdb", after / "sales.duckdb", "silver", SILVER
        )
    )
    for path in (before, after):
        with duckdb.connect(str(path / "market.duckdb"), read_only=True) as db:
            validate_gold(db)

    def reviews(path):
        rows = json.loads((path / "reviews.json").read_bytes())
        return sorted(json.dumps(row, sort_keys=True) for row in rows)

    if reviews(before) != reviews(after):
        raise ValueError("Silver review contents differ")
    if any(any(counts) for counts in differences.values()):
        raise ValueError(f"Row differences (missing, extra): {differences}")
    return differences


class Backfill:
    def __init__(self, session, stack):
        outputs = session.client("cloudformation").describe_stacks(StackName=stack)[
            "Stacks"
        ][0]["Outputs"]
        config = {o["OutputKey"]: o["OutputValue"] for o in outputs}
        self.workflow = config["PipelineWorkflow"]
        self.bucket = config["LakeBucket"]
        self.s3 = session.client("s3")
        self.glue = session.client("glue")
        # StartWorkflowRun has no idempotency token. Do not automatically repeat a timed-out start.
        self.starter = session.client(
            "glue", config=Config(retries={"total_max_attempts": 1})
        )

    def read(self, key):
        return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def state(self):
        objects = {}
        for prefix in ("bronze/", "_metadata/manifests/"):
            for page in self.s3.get_paginator("list_objects_v2").paginate(
                Bucket=self.bucket, Prefix=prefix
            ):
                for obj in page.get("Contents", []):
                    objects[obj["Key"]] = obj["ETag"]
        return {
            "objects": objects,
            "watermark": json.loads(self.read("_metadata/watermarks/reviews.json")),
        }

    def start(self, day):
        # Glue can still hold the concurrency slot after all six jobs succeed.
        for attempt in range(9):
            try:
                return self.starter.start_workflow_run(
                    Name=self.workflow, RunProperties={"logical_date": day}
                )["RunId"]
            except self.starter.exceptions.ConcurrentRunsExceededException:
                if attempt == 8:
                    raise
                print(
                    f"{day}: waiting for the previous workflow to release its slot",
                    flush=True,
                )
                time.sleep(15)

    def wait(self, run_id, day):
        deadline = time.monotonic() + 1800
        while time.monotonic() < deadline:
            run = self.glue.get_workflow_run(
                Name=self.workflow, RunId=run_id, IncludeGraph=True
            )["Run"]
            stats = run["Statistics"]
            if run.get("WorkflowRunProperties", {}).get("logical_date") != day:
                raise ValueError(f"Wrong logical date for {run_id}")
            if (
                run["Status"] == "COMPLETED"
                and stats["SucceededActions"] == stats["TotalActions"] == 6
            ):
                return
            for node in run["Graph"]["Nodes"]:
                for attempt in node.get("JobDetails", {}).get("JobRuns", []):
                    if attempt["JobRunState"] in (
                        "FAILED",
                        "TIMEOUT",
                        "STOPPED",
                        "ERROR",
                    ):
                        if (
                            node["Name"].endswith("-ingest_api")
                            and attempt.get("Attempt", 0) < 2
                        ):
                            continue
                        raise RuntimeError(f"{node['Name']} failed in {run_id}")
            if run["Status"] in ("STOPPED", "ERROR"):
                raise RuntimeError(f"{run_id}: {run['Status']}")
            # Glue can temporarily report COMPLETED while scheduling a retry or trigger.
            time.sleep(15)
        raise TimeoutError(f"Inspect {run_id} before resuming")

    def snapshot(self, run_id, day, folder):
        self.wait(run_id, day)
        report = json.loads(self.read(f"_metadata/run_reports/workflow/{run_id}.json"))
        if (
            report["workflow_run_id"] != run_id
            or report["run_tests"]["status"] != "PASSED"
        ):
            raise ValueError(f"Unverified run {run_id}")
        if day:
            if any(
                item["logical_date"] != day
                for item in [report] + [report[k] for k in STAGES]
            ):
                raise ValueError(f"Inconsistent stage dates for {run_id}")
            if any(sum(report[k]["records_loaded"].values()) for k in STAGES[:2]):
                raise ValueError("Replay loaded new source records")
        logical = report.get("logical_date")
        suffix = f"logical_date={logical}/{run_id}" if logical else run_id
        if report["gold_key"] != f"gold/workflow/{suffix}/market.duckdb":
            raise ValueError("Unexpected snapshot location")
        gold = self.read(report["gold_key"])
        digest = hashlib.sha256(gold).hexdigest()
        if any(report[k]["sha256"] != digest for k in ("run_tests", "silver_to_gold")):
            raise ValueError(f"Failed gold checksum for {run_id}")
        (folder / "market.duckdb").write_bytes(gold)
        for name in ("sales.duckdb", "reviews.json"):
            (folder / name).write_bytes(
                self.read(f"silver/sales/workflow/{suffix}/{name}")
            )
        return report

    def verify(self, baseline, days, directory, execute):
        directory.mkdir(exist_ok=True, parents=True)
        initial = directory / "initial.json"
        if not initial.exists():
            if not execute:
                raise ValueError("Missing pre-backfill inventory")
            initial.write_text(json.dumps(self.state()))
        state = json.loads(initial.read_text())
        evidence = {
            "baseline": baseline,
            "bronze_objects": sum(k.startswith("bronze/") for k in state["objects"]),
            "watermark": state["watermark"]["posted_at"],
            "manifests": sum(
                k.startswith("_metadata/manifests/") for k in state["objects"]
            ),
            "inventory_sha256": hashlib.sha256(
                json.dumps(state, sort_keys=True).encode()
            ).hexdigest(),
            "runs": {},
        }
        with tempfile.TemporaryDirectory() as tmp:
            before = Path(tmp)
            normal = self.snapshot(baseline, None, before)
            evidence["baseline_counts"] = normal["silver_to_gold"]["rows"]
            evidence["baseline_net_sales_gbp"] = normal["run_tests"]["net_sales_gbp"]
            for day in days:
                if self.state() != state:
                    raise ValueError("Bronze, manifests or watermark changed")
                marker = directory / day
                if not marker.exists():
                    if not execute:
                        raise ValueError(f"No saved run ID for {day}")
                    run_id = self.start(day)
                    marker.write_text(run_id)
                run_id = marker.read_text().strip()
                print(day, run_id, flush=True)
                with tempfile.TemporaryDirectory() as tmp_after:
                    after = Path(tmp_after)
                    report = self.snapshot(run_id, day, after)
                    differences = compare(before, after)
                if self.state() != state:
                    raise ValueError("Bronze, manifests or watermark changed")
                if (
                    normal["run_tests"]["net_sales_gbp"]
                    != report["run_tests"]["net_sales_gbp"]
                ):
                    raise ValueError("Net sales mismatch")
                evidence["runs"][day] = {
                    "run_id": run_id,
                    "row_differences": differences,
                    "silver_reviews_equal": True,
                    "unchanged_inputs": True,
                    "new_bronze_rows": sum(
                        sum(report[stage]["records_loaded"].values())
                        for stage in STAGES[:2]
                    ),
                    "rejected": report["bronze_to_silver"]["sales_rejected"],
                    "duplicates": report["bronze_to_silver"]["sales_duplicates"],
                    "gold_counts": report["silver_to_gold"]["rows"],
                    "net_sales_gbp": report["run_tests"]["net_sales_gbp"],
                }
                (directory / (day + ".json")).write_text(
                    json.dumps(report, indent=2) + "\n"
                )
                print(day, "verified", flush=True)
        return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument(
        "--baseline",
        required=True,
        help="Normal Glue workflow run ID without a date override",
    )
    parser.add_argument("--directory", type=Path, default=Path("output/backfill"))
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Start missing dates (billable). Default verifies saved IDs only.",
    )
    parser.add_argument("--profile")
    parser.add_argument("--region", default="eu-west-2")
    parser.add_argument("--stack", default="fish-market-bronze")
    args = parser.parse_args()
    days = dates(args.start, args.end)
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    evidence = Backfill(session, args.stack).verify(
        args.baseline, days, args.directory, args.execute
    )
    target = args.directory / "verification.json"
    target.write_text(json.dumps(evidence, indent=2) + "\n")
    print(target)


if __name__ == "__main__":
    main()
