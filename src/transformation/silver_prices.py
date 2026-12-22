"""Load, verify and demonstrate a guarded Iceberg update on silver.prices."""

import argparse
import hashlib
import json
import os
import time
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile

import boto3
from botocore.config import Config


def read(s3, bucket, key):
    return s3.get_object(Bucket=bucket, Key=key)["Body"].read()


def latest_prices(s3, bucket):
    candidates = []
    pages = s3.get_paginator("list_objects_v2")
    for page in pages.paginate(Bucket=bucket, Prefix="_metadata/manifests/files/"):
        for obj in page.get("Contents", []):
            if not obj["Key"].endswith("/manifest.json"):
                continue
            batch = json.loads(read(s3, bucket, obj["Key"]))
            if batch["status"] == "SUCCESS":
                for entry in batch["files"]:
                    if entry["dataset"] == "price_list":
                        candidates.append(entry)
    if not candidates:
        raise ValueError("No committed bronze price_list batch")
    entry = max(candidates, key=lambda e: e["ingested_at"])
    key = entry["destination"]
    if not key.startswith("bronze/files/price_list/") or not key.endswith(
        "/price_list.json"
    ):
        raise ValueError("Unexpected price list path")
    data = read(s3, bucket, key)
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError("Price list checksum mismatch")
    rows = parse_prices(data)
    if len(rows) != entry["record_count"]:
        raise ValueError("Price list count mismatch")
    return key, rows


def parse_prices(data):
    rows = []
    for item in json.loads(data, parse_float=Decimal):
        fid, name = item["fish_id"], item["fish"]
        if not all(isinstance(v, str) and v.strip() for v in (fid, name)):
            raise ValueError("Missing fish ID or name")
        price = Decimal(item["price_gbp"])
        if not 0 < price < 10**10 or price != price.quantize(Decimal("0.01")):
            raise ValueError("Price must fit positive DECIMAL(12,2)")
        start = date.fromisoformat(item["valid_from"])
        end = item["valid_to"]
        if end is not None:
            end = date.fromisoformat(end)
            if end < start:
                raise ValueError("Reversed price period")
        rows.append((fid, name, f"{price:.2f}", str(start), str(end) if end else None))
    if not rows:
        raise ValueError("Empty price list")
    rows.sort(key=lambda row: (row[0], row[3]))
    for prev, curr in zip(rows, rows[1:]):
        if prev[0] == curr[0] and (prev[4] is None or prev[4] >= curr[3]):
            raise ValueError("Overlapping price periods")
    return rows


def literal(value):
    return "'" + value.replace("'", "''") + "'"


def create_sql(location, rows):
    # The small reference array fits in one atomic Athena CTAS statement.
    values = []
    for fid, name, price, start, end in rows:
        stop = f"DATE '{end}'" if end else "CAST(NULL AS DATE)"
        values.append(
            f"({literal(fid)}, {literal(name)}, DECIMAL '{price}', DATE '{start}', {stop})"
        )
    return f"""CREATE TABLE silver.prices
    WITH (table_type='ICEBERG', is_external=false, location={literal(location)}, format='PARQUET')
    AS SELECT fish_id, fish, CAST(amount AS DECIMAL(12,2)) AS price_gbp, valid_from, valid_to
    FROM (VALUES {", ".join(values)}) AS prices(fish_id, fish, amount, valid_from, valid_to)"""


def query(athena, bucket, sql):
    result = athena.start_query_execution(
        QueryString=sql,
        WorkGroup="primary",
        ResultConfiguration={
            "OutputLocation": f"s3://{bucket}/_metadata/athena/prices/"
        },
    )
    query_id = result["QueryExecutionId"]
    while True:
        status = athena.get_query_execution(QueryExecutionId=query_id)[
            "QueryExecution"
        ]["Status"]
        if status["State"] == "SUCCEEDED":
            return query_id
        if status["State"] in ("FAILED", "CANCELLED"):
            raise RuntimeError(
                f"{query_id}: {status.get('StateChangeReason', status['State'])}"
            )
        time.sleep(1)


COLUMNS = "fish_id, fish, price_gbp, valid_from, valid_to"
OLD_PRICE = ("F07", "Salmon", "13.50", "2025-06-01", None)
NEW_PRICE = ("F07", "Salmon", "14.00", "2025-06-01", None)
UPDATE_PRICE = """UPDATE silver.prices
SET price_gbp = DECIMAL '14.00'
WHERE fish_id = 'F07' AND valid_from = DATE '2025-06-01'
  AND valid_to IS NULL AND price_gbp = DECIMAL '13.50'"""
SNAPSHOTS = """SELECT committed_at, snapshot_id, parent_id, operation
FROM silver."prices$snapshots" ORDER BY committed_at"""


def results(athena, bucket, sql):
    query_id = query(athena, bucket, sql)
    rows = []
    pages = athena.get_paginator("get_query_results")
    for page in pages.paginate(QueryExecutionId=query_id):
        for row in page["ResultSet"]["Rows"]:
            rows.append(tuple(col.get("VarCharValue") for col in row["Data"]))
    return rows[1:]


def read_prices(athena, bucket, snapshot=None):
    version = "" if snapshot is None else f" FOR VERSION AS OF {int(snapshot)}"
    sql = f"SELECT {COLUMNS} FROM silver.prices{version} ORDER BY fish_id, valid_from"
    return results(athena, bucket, sql)


def updated_rows(rows):
    if rows.count(OLD_PRICE) != 1:
        raise ValueError("Expected exactly one open salmon price at 13.50")
    return [NEW_PRICE if row == OLD_PRICE else row for row in rows]


def price_update(athena, bucket, before, rows, actual):
    expected = updated_rows(rows)
    history = results(athena, bucket, SNAPSHOTS)
    if actual != rows or history[-1][1] != before:
        raise ValueError("Snapshot or source changed. No update submitted.")
    update_id = query(athena, bucket, UPDATE_PRICE)
    history = results(athena, bucket, SNAPSHOTS)
    if history[-1][2] != before:
        raise ValueError("Unexpected parent snapshot after update")
    old = read_prices(athena, bucket, before)
    current = read_prices(athena, bucket)
    if old != rows or current != expected:
        raise ValueError("Historical or current table differs from expected rows")
    return {
        "status": "UPDATED",
        "update_query_id": update_id,
        "snapshots": history,
        "previous_row": old[rows.index(OLD_PRICE)],
        "current_row": current[rows.index(OLD_PRICE)],
        "rows": len(current),
    }


def add_promotion(athena, bucket, columns, expected_rows):
    types = {c["Name"].lower(): c["Type"].lower() for c in columns}
    created = "is_promotion" not in types
    if created:
        query(
            athena,
            bucket,
            "ALTER TABLE silver.prices ADD COLUMNS (is_promotion BOOLEAN)",
        )
    elif types["is_promotion"] != "boolean":
        raise ValueError("Expected a boolean is_promotion column")
    [(total, populated)] = results(
        athena, bucket, "SELECT count(*), count(is_promotion) FROM silver.prices"
    )
    if int(total) != expected_rows or (created and int(populated)):
        raise ValueError("Unexpected row or promotion count after schema change")
    return {
        "status": "COLUMN_ADDED" if created else "COLUMN_VERIFIED",
        "rows": int(total),
        "null_promotions": int(total) - int(populated),
    }


def handler(event, context):
    bucket = os.environ["LAKE_BUCKET"]
    location = f"s3://{bucket}/silver/prices/"
    source, rows = latest_prices(boto3.client("s3"), bucket)
    glue = boto3.client("glue")
    athena = boto3.client("athena")
    created = False
    try:
        table = glue.get_table(DatabaseName="silver", Name="prices")["Table"]
    except glue.exceptions.EntityNotFoundException:
        if event.get("action") in ("update_salmon", "add_promotion"):
            raise
        query(athena, bucket, create_sql(location, rows))
        created = True
        table = glue.get_table(DatabaseName="silver", Name="prices")["Table"]
    if table["Parameters"].get("table_type", "").upper() != "ICEBERG" or table[
        "StorageDescriptor"
    ]["Location"].rstrip("/") != location.rstrip("/"):
        raise ValueError("Unexpected silver.prices format or location")
    actual = read_prices(athena, bucket)
    if event.get("action") == "update_salmon":
        return price_update(athena, bucket, str(event["snapshot_id"]), rows, actual)
    status = "CREATED" if created else "VERIFIED"
    history = results(athena, bucket, SNAPSHOTS)
    if actual != rows:
        # Only accept the exercise change if its parent still matches bronze.
        if OLD_PRICE not in rows or actual != updated_rows(rows):
            raise ValueError("Unexpected difference between silver and bronze")
        parent = history[-1][2]
        if not parent or read_prices(athena, bucket, parent) != rows:
            raise ValueError("Cannot verify the source snapshot")
        status = "VERIFIED_WITH_PRICE_UPDATE"
    if event.get("action") == "add_promotion":
        promotion = add_promotion(
            athena, bucket, table["StorageDescriptor"]["Columns"], len(actual)
        )
        return {**promotion, "snapshots": history}
    return {
        "table": "silver.prices",
        "snapshots": history,
        "status": status,
        "source": source,
        "rows": len(rows),
        "metadata": table["Parameters"]["metadata_location"],
    }


REPORT_START = "<!-- silver-prices:start -->"
REPORT_END = "<!-- silver-prices:end -->"


def update_report(path, result):
    """Replace the latest run while preserving the hand-written walkthrough."""
    if result.get("status") not in {
        "CREATED",
        "VERIFIED",
        "VERIFIED_WITH_PRICE_UPDATE",
        "UPDATED",
        "COLUMN_ADDED",
        "COLUMN_VERIFIED",
    } or not isinstance(result.get("rows"), int):
        raise ValueError("Expected a successful silver prices result")
    text = path.read_text(encoding="utf-8")
    if text.count(REPORT_START) != 1 or text.count(REPORT_END) != 1:
        raise ValueError("Missing or duplicate silver prices report markers")
    before, rest = text.split(REPORT_START)
    _, after = rest.split(REPORT_END)
    lines = [
        "## Latest run",
        "",
        f"Recorded at {datetime.now(timezone.utc).isoformat(timespec='microseconds')}",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Status | `{result['status']}` |",
        f"| Price periods | {result['rows']} |",
    ]
    for key, label in (
        ("null_promotions", "NULL promotions"),
        ("update_query_id", "Update query ID"),
        ("source", "Bronze source"),
        ("metadata", "Iceberg metadata"),
    ):
        if key in result:
            lines.append(f"| {label} | `{result[key]}` |")
    if "previous_row" in result:
        old, new = result["previous_row"], result["current_row"]
        lines.append(f"| {old[1]} ({old[0]}) from {old[3]} | £{old[2]} → £{new[2]} |")
    if result.get("snapshots"):
        lines.extend(
            [
                "",
                "| Committed at | Snapshot ID | Parent ID | Operation |",
                "|---|---|---|---|",
            ]
        )
        for stamp, snapshot, parent, operation in result["snapshots"]:
            lines.append(
                f"| {stamp} | `{snapshot}` | `{parent or 'NULL'}` | {operation} |"
            )
    block = "\n".join(lines)
    with NamedTemporaryFile(
        "w", dir=path.parent, encoding="utf-8", delete=False
    ) as tmp:
        tmp.write(f"{before}{REPORT_START}\n{block}\n{REPORT_END}{after}")
    temp = Path(tmp.name)
    temp.chmod(path.stat().st_mode)
    temp.replace(path)


def main():
    parser = argparse.ArgumentParser(
        description="Refresh the silver prices Markdown report."
    )
    parser.add_argument("--profile", default="rtiru-solirius")
    parser.add_argument("--region", default="eu-west-2")
    parser.add_argument("--function", default="fish-market-bronze-silver-prices")
    parser.add_argument(
        "--action",
        choices=["verify", "update_salmon", "add_promotion"],
        default="verify",
    )
    parser.add_argument("--snapshot-id", type=int)
    parser.add_argument(
        "--result", type=Path, help="Read a saved Lambda response without calling AWS"
    )
    args = parser.parse_args()
    if (args.action == "update_salmon") != (args.snapshot_id is not None):
        parser.error("--snapshot-id is required only with --action update_salmon")
    if args.result and args.action != "verify":
        parser.error("Use --result without an action")
    path = Path(__file__).resolve().parents[2] / "docs/iceberg-time-travel.md"
    if args.result:
        result = json.loads(args.result.read_text(encoding="utf-8"))
    else:
        event = {"action": args.action}
        if args.snapshot_id is not None:
            event["snapshot_id"] = str(args.snapshot_id)
        session = boto3.Session(profile_name=args.profile, region_name=args.region)
        client = session.client(
            "lambda", config=Config(read_timeout=910, retries={"total_max_attempts": 1})
        )
        response = client.invoke(
            FunctionName=args.function, Payload=json.dumps(event).encode()
        )
        if response.get("FunctionError"):
            raise RuntimeError(
                "Silver prices Lambda failed. Check its CloudWatch logs."
            )
        result = json.load(response["Payload"])
    update_report(path, result)
    print(json.dumps(result, indent=2))
    print(f"Updated {path}")


if __name__ == "__main__":
    main()
