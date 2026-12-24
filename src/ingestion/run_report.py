"""One report per loader invocation, including failures and unchanged inputs."""

import json
from contextlib import contextmanager
from datetime import datetime, timezone
from time import monotonic
from uuid import uuid4


@contextmanager
def run_report(lake, source_type, datasets):
    start = monotonic()
    batch_id = str(uuid4())
    report = {
        "batch_id": batch_id,
        "source_type": source_type,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "records_read": dict.fromkeys(datasets, 0),
        "records_loaded": dict.fromkeys(datasets, 0),
        "retries": 0,
        "status": "FAILED",
    }
    try:
        yield report
        if report["status"] != "SUCCESS":
            report["status"] = "NO_CHANGE"
    finally:
        report["duration_seconds"] = round(monotonic() - start, 6)
        print(json.dumps(report))
        directory = lake / "_metadata" / "run_reports"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{batch_id}.json"
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        temp.replace(path)
