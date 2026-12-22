"""Check stored sales against the training contract and optionally another snapshot."""

import argparse
import json
import os
import re
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

import duckdb

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.transformation.silver_sales import build

ROOT = Path(__file__).resolve().parents[1]
TABLES = ("sales", "sales_rejected", "sales_duplicates")
EXPECTED = {
    "accepted": 16901,
    "distinct_ids": 16901,
    "refunds": 63,
    "corrections": 72,
    "warnings": 106,
    "both_flags": 1,
    "net_gbp": Decimal("725115.99"),
    "missing_required": 0,
    "unresolved": 4,
    "invalid_totals": 0,
    "identity_errors": 0,
    "invalid_domains": 0,
    "invalid_references": 0,
    "rejected": 3,
    "duplicates": 101,
}


def compare(db, left, right):
    errors = 0
    for table in TABLES:
        fields = "* EXCLUDE (rejected_at)" if table == "sales_rejected" else "*"
        a, b = [
            f"SELECT {fields} FROM {alias}.silver.{table}" for alias in (left, right)
        ]
        missing, extra = [
            db.execute(f"SELECT count(*) FROM ({x} EXCEPT ALL {y})").fetchone()[0]
            for x, y in ((a, b), (b, a))
        ]
        print(f"{right} vs {left} / {table}: missing={missing}, extra={extra}")
        errors += missing + extra
    return errors


def audit(db, alias, path, spec):
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} missing. Build silver with python src/transformation/silver_sales.py"
        )
    escaped = str(path.resolve()).replace("'", "''")
    db.execute(f"ATTACH '{escaped}' AS {alias} (READ_ONLY)")
    schema = f"{alias}.silver"
    cols = db.execute(f"DESCRIBE {schema}.sales").fetchall()
    if [(c[0], c[1]) for c in cols] != [c[:2] for c in spec]:
        raise ValueError(f"{alias}: column names, order or types differ from contract")
    if [c[0] for c in cols if c[3] == "PRI"] != ["sales_line_id"]:
        raise ValueError(f"{alias}: unexpected primary key")
    gaps = [c[0] for c, s in zip(cols, spec) if c[2] != s[2].upper()]
    print(
        f"\n{alias}: {len(cols)} column names and types match, primary key sales_line_id"
    )
    if gaps:
        print(f"WARN: {len(gaps)} nullability differences: {', '.join(gaps)}")
    required = " OR ".join(f"s.{k} IS NULL" for k, _, v in spec if v == "No")
    values = db.execute(f"""
        SELECT count(*) AS accepted, count(DISTINCT sales_line_id) AS distinct_ids,
            sum(is_refund) AS refunds, sum(total_corrected) AS corrections,
            sum(price_mismatch) AS warnings, sum(price_mismatch AND total_corrected) AS both_flags,
            sum(line_total_gbp) AS net_gbp, countif({required}) AS missing_required,
            countif(s.customer_id IS NULL) AS unresolved,
            countif(line_total_gbp <> round(quantity::DECIMAL(10,0)*unit_price_gbp*(1-discount_pct*0.01),2)
                OR reported_line_total_gbp <> line_total_gbp * if(total_corrected,10,1)
                OR price_mismatch <> (unit_price_gbp <> list_price_gbp)) AS invalid_totals,
            countif(s.customer_id IS DISTINCT FROM r.customer_id
                OR s.match_method IS DISTINCT FROM r.match_method) AS identity_errors,
            countif(s.sales_channel NOT IN ('walk_in','phone','online')
                OR s.payment_method NOT IN ('cash','card','invoice')
                OR s.quantity=0 OR s.is_refund<>(s.quantity<0)
                OR s.unit_price_gbp<=0 OR s.discount_pct NOT BETWEEN 0 AND 100
                OR s.ordered_at::date NOT BETWEEN '2024-01-01' AND '2025-12-31'
                OR NOT regexp_full_match(s.order_id,'FM-[0-9]{{6}}')
                OR NOT regexp_full_match(s.phone,'[0-9]{{11}}')
                OR NOT regexp_full_match(s.postcode,'[A-Z0-9]{{5,7}}')
                OR (s.delivery_address IS NULL)<>(s.postcode IS NULL)
                OR (s.sales_channel<>'walk_in' AND s.postcode IS NULL)) AS invalid_domains,
            countif((SELECT count(*) FROM 'data/reference/fish_catalogue.json' f
                     WHERE f.fish_id=s.fish_id AND f.name=s.fish_name)<>1
                OR (SELECT count(*) FROM 'data/reference/stores.csv' f
                    WHERE f.store_id=s.store_id)<>1
                OR (SELECT count(*) FROM 'data/reference/price_list.json' p
                    WHERE p.fish_id=s.fish_id AND s.ordered_at::date>=p.valid_from
                      AND (p.valid_to IS NULL OR s.ordered_at::date<=p.valid_to)
                      AND p.price_gbp=s.list_price_gbp)<>1) AS invalid_references,
            (SELECT count(*) FROM {schema}.sales_rejected) AS rejected,
            (SELECT count(*) FROM {schema}.sales_duplicates) AS duplicates
        FROM {schema}.sales s LEFT JOIN resolved_sales r ON s.source_row_number=r.csv_row
    """)
    actual = dict(zip([c[0] for c in values.description], values.fetchone()))
    print(", ".join(f"{k}={v}" for k, v in actual.items()))
    errors = 0
    for key, expected in EXPECTED.items():
        if actual[key] != expected:
            print(f"FAIL: {key} expected {expected}, found {actual[key]}")
            errors += 1
    errors += db.execute(
        f"SELECT count(*) FROM {schema}.sales_rejected WHERE rejected_at IS NULL"
    ).fetchone()[0]
    errors += compare(db, "memory", alias)
    return errors, len(gaps)


def download(args, path):
    import boto3

    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    glue = session.client("glue")
    try:
        glue.get_table(DatabaseName="silver", Name="sales")
        registered = True
    except glue.exceptions.EntityNotFoundException:
        registered = False
    print("Glue silver.sales:", "registered" if registered else "WARN: absent")
    s3 = session.client("s3")
    prefix = "_metadata/run_reports/workflow/"
    if args.run_id:
        keys = [prefix + args.run_id + ".json"]
    else:
        pages = s3.get_paginator("list_objects_v2").paginate(
            Bucket=args.bucket, Prefix=prefix
        )
        reports = [
            obj
            for page in pages
            for obj in page.get("Contents", [])
            if obj["Key"].endswith(".json")
        ]
        keys = [
            o["Key"]
            for o in sorted(reports, key=lambda o: o["LastModified"], reverse=True)
        ]
    for key in keys:
        report = json.loads(s3.get_object(Bucket=args.bucket, Key=key)["Body"].read())
        if report["run_tests"]["status"] != "PASSED":
            continue
        run = report["workflow_run_id"]
        if key != prefix + run + ".json":
            raise ValueError("Report/run ID mismatch")
        day = report.get("logical_date")
        folder = f"logical_date={day}/{run}" if day else run
        source = f"silver/sales/workflow/{folder}/sales.duckdb"
        print("AWS snapshot:", source)
        s3.download_file(args.bucket, source, str(path))
        return registered
    raise ValueError("No published workflow with passing tests found")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local", type=Path, default=ROOT / "lake/silver/sales/sales.duckdb"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--aws", action="store_true")
    group.add_argument("--compare", type=Path, help="Second offline DuckDB snapshot")
    parser.add_argument("--run-id", help="Pin a published AWS workflow")
    parser.add_argument("--profile", default="rtiru-solirius")
    parser.add_argument("--region", default="eu-west-2")
    parser.add_argument("--bucket", default="fish-market-bronze-lake-1ntqfdml130c")
    parser.add_argument(
        "--strict", action="store_true", help="Fail on schema or catalog warnings too"
    )
    args = parser.parse_args()
    if args.run_id and not args.aws:
        parser.error("--run-id requires --aws")
    local = args.local.resolve()
    other = args.compare.resolve() if args.compare else None
    os.chdir(ROOT)
    contract = Path("docs/silver-data-contract.md").read_text()
    spec = re.findall(r"^\| `(\w+)` \| ([A-Z0-9(),]+) \| (Yes|No) \|", contract, re.M)
    if len(spec) != 28:
        raise ValueError("Expected 28 column definitions in the v1 contract")
    with tempfile.TemporaryDirectory() as tmp, duckdb.connect() as db:
        files = {p.stem: p for p in Path("data/reference").glob("*") if p.is_file()}
        files["fish_market_sales"] = Path("data/raw/fish_market_sales.csv")
        build(db, files, expected=17005)
        db.execute(Path("scripts/customer_identity.sql").read_text())
        errors, warnings = audit(db, "local_copy", local, spec)
        if args.aws:
            other = Path(tmp) / "aws.duckdb"
            warnings += int(not download(args, other))
        if other:
            failures, gaps = audit(db, "comparison", other, spec)
            errors += failures + compare(db, "local_copy", "comparison")
            warnings += gaps
    failed = bool(errors or (args.strict and warnings))
    print(f"{'FAIL' if failed else 'PASS'}: {warnings} schema/catalog warnings")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
