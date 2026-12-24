"""Export one fish-market Glue workflow run and its S3 report to Excel and Markdown."""

import argparse
import json
from datetime import timezone
from decimal import Decimal
from pathlib import Path

import boto3
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def fetch(session, stack, run_id):
    outputs = session.client("cloudformation").describe_stacks(StackName=stack)[
        "Stacks"
    ][0]["Outputs"]
    settings = {o["OutputKey"]: o["OutputValue"] for o in outputs}
    workflow = settings["PipelineWorkflow"]
    run = session.client("glue").get_workflow_run(
        Name=workflow, RunId=run_id, IncludeGraph=True
    )["Run"]
    jobs = [
        j
        for node in run["Graph"]["Nodes"]
        for j in node.get("JobDetails", {}).get("JobRuns", [])
    ]
    stats = run["Statistics"]
    if not jobs or stats["SucceededActions"] != stats["TotalActions"]:
        raise ValueError(
            f"Run has no complete published results yet. Glue statistics: {stats}"
        )
    bucket = settings["LakeBucket"]
    key = f"_metadata/run_reports/workflow/{run_id}.json"
    report = json.loads(
        session.client("s3").get_object(Bucket=bucket, Key=key)["Body"].read()
    )
    if (
        report["workflow_run_id"] != run_id
        or report["run_tests"]["sha256"] != report["silver_to_gold"]["sha256"]
    ):
        raise ValueError("Report run ID or gold checksum mismatch")
    return workflow, bucket, report, jobs


def tables(workflow, bucket, report, jobs):
    jobs = sorted(jobs, key=lambda j: j["StartedOn"])
    start = jobs[0]["StartedOn"]
    end = max(j["CompletedOn"] for j in jobs)
    run_id = report["workflow_run_id"]
    api = [j for j in jobs if j["JobName"].endswith("-ingest_api")]
    metrics = [
        ["Workflow", workflow],
        ["Logical date", report.get("logical_date", "Not recorded")],
        ["Date (UTC)", start.astimezone(timezone.utc).date().isoformat()],
        [
            "Successful jobs",
            len({j["JobName"] for j in jobs if j["JobRunState"] == "SUCCEEDED"}),
        ],
        ["Total attempts", len(jobs)],
        ["API task retries", len(api) - 1],
        [
            "First job start to last job finish (seconds)",
            round((end - start).total_seconds(), 3),
        ],
        ["First loader start to report creation (seconds)", report["duration_seconds"]],
        ["Gold validation", report["run_tests"]["status"]],
        ["Net sales (GBP)", Decimal(report["run_tests"]["net_sales_gbp"])],
        ["Sales lines", report["silver_to_gold"]["rows"]["fact_sales"]],
        ["Reviews", report["silver_to_gold"]["rows"]["fact_reviews"]],
    ]
    if len(api) > 1:
        gap = (api[1]["StartedOn"] - api[0]["CompletedOn"]).total_seconds()
        metrics.append(["Gap before first API retry (seconds)", round(gap, 3)])
    attempts = []
    sources = []
    for job in jobs:

        def stamp(field):
            return (
                job[field]
                .astimezone(timezone.utc)
                .isoformat(sep=" ", timespec="milliseconds")[:-6]
            )

        attempts.append(
            [
                job["JobName"].removeprefix(workflow.removesuffix("-pipeline") + "-"),
                job.get("Attempt", 0) + 1,
                job["JobRunState"],
                stamp("StartedOn"),
                stamp("CompletedOn"),
                round((job["CompletedOn"] - job["StartedOn"]).total_seconds(), 3),
                job.get("ErrorMessage", ""),
                job["Id"],
            ]
        )
    for name in ("ingest_files", "ingest_api"):
        loader = report[name]
        for dataset, count in loader["records_read"].items():
            sources.append(
                [
                    name,
                    dataset,
                    loader["status"],
                    count,
                    loader["records_loaded"][dataset],
                ]
            )
    if "summary" in report:
        summary = report["summary"]
        metrics.extend([f"Tests {key}", n] for key, n in summary["tests"].items())
        counts = [
            [layer.title(), table, n]
            for layer, rows in summary["rows"].items()
            for table, n in rows.items()
        ]
    else:
        silver = report["bronze_to_silver"]
        counts = [["Bronze", "sales", silver["source_lines"]]]
        counts.extend(
            ["Silver", key, n]
            for key, n in silver.items()
            if isinstance(n, int) and key != "source_lines"
        )
        counts.extend(
            ["Gold", key, n] for key, n in report["silver_to_gold"]["rows"].items()
        )
    return [
        ("Summary", ["Metric", "Value"], metrics, [51, 39]),
        (
            "Job attempts",
            [
                "Job",
                "Attempt",
                "Status",
                "Start UTC",
                "End UTC",
                "Elapsed (s)",
                "Error",
                "Glue job run ID",
            ],
            attempts,
            [23, 12, 17, 29, 29, 17, 52, 47],
        ),
        (
            "Ingestion",
            ["Loader", "Source", "Status", "Read", "New rows"],
            sources,
            [21, 26, 21, 14, 16],
        ),
        ("Row counts", ["Layer", "Dataset or measure", "Rows"], counts, [18, 32, 18]),
        (
            "Evidence",
            ["Reference", "Value"],
            [
                ["Workflow run ID", run_id],
                [
                    "Report",
                    f"s3://{bucket}/_metadata/run_reports/workflow/{run_id}.json",
                ],
                ["Gold database", f"s3://{bucket}/{report['gold_key']}"],
                ["Verified SHA-256", report["run_tests"]["sha256"]],
                ["File batch", report["ingest_files"]["batch_id"]],
                ["API batch", report["ingest_api"]["batch_id"]],
            ],
            [24, 82],
        ),
    ]


def display(value):
    if isinstance(value, Decimal):
        return f"£{value:,.2f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value).replace("|", r"\|").replace("\n", " ")


def export(base, sections):
    base.parent.mkdir(parents=True, exist_ok=True)
    book = Workbook()
    book.remove(book.active)
    lines = [
        "# Fish market | Glue run report",
        "",
        "Attempts start at 1. NO_CHANGE means ingestion found no new records. Silver and gold still process the committed snapshot.",
    ]
    for title, header, rows, widths in sections:
        sheet = book.create_sheet(title)
        sheet.sheet_view.showGridLines = False
        sheet.freeze_panes = "B2"
        sheet.append(header)
        lines.extend(
            [
                "",
                "## " + title,
                "",
                "| " + " | ".join(header) + " |",
                "|" + "---|" * len(header),
            ]
        )
        for row in rows:
            sheet.append(row)
            lines.append("| " + " | ".join(map(display, row)) + " |")
        for i, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(i)].width = width
        for i, row in enumerate(sheet.rows, 1):
            sheet.row_dimensions[i].height = (
                46 if title in ("Job attempts", "Evidence") and i > 1 else 27
            )
            for cell in row:
                value = cell.value
                if isinstance(value, str):
                    cell.data_type = "s"
                color = "183653" if i == 1 else "EEF5FA" if i % 2 == 0 else "FFFFFF"
                if value in ("SUCCEEDED", "PASSED"):
                    color = "CBF2E0"
                if value == "FAILED":
                    color = "FFD7D2"
                cell.fill = PatternFill("solid", fgColor=color)
                cell.font = Font(
                    name="Calibri",
                    size=11,
                    bold=i == 1 or cell.column == 1,
                    color="FFFFFF" if i == 1 else "17364B",
                )
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                if isinstance(value, Decimal):
                    cell.number_format = '"£"#,##0.00'
                elif isinstance(value, int):
                    cell.number_format = "#,##0"
        if title not in ("Summary", "Evidence"):
            sheet.auto_filter.ref = sheet.dimensions
    book.save(base.with_suffix(".xlsx"))
    base.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id")
    parser.add_argument("--profile")
    parser.add_argument("--region", default="eu-west-2")
    parser.add_argument("--stack", default="fish-market-bronze")
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    base = args.output / f"glue-{args.run_id[:15]}"
    export(base, tables(*fetch(session, args.stack, args.run_id)))
    print(base.with_suffix(".xlsx"), base.with_suffix(".md"), sep="\n")
