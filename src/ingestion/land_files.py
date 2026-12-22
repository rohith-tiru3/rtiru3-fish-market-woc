"""Land the batch files unchanged in the local bronze layer."""

import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .run_report import run_report
else:
    from run_report import run_report

ROOT = Path(__file__).resolve().parents[2]
SOURCES = (
    "raw/fish_market_sales.csv",
    "raw/customer_reviews.jsonl",
    "reference/stores.csv",
    "reference/fish_catalogue.json",
    "reference/price_list.json",
)


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def record_count(name, data):
    if name.endswith(".csv"):
        rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""))
        next(rows)  # Header
        return sum(1 for _ in rows)
    if name.endswith(".jsonl"):
        return sum(1 for line in data.splitlines() if line.strip())
    return len(json.loads(data))


def land_files(source_root, lake):
    with run_report(lake, "files", [Path(src).stem for src in SOURCES]) as report:
        return _land_files(source_root, lake, report)


def _land_files(source_root, lake, report):
    started = datetime.fromisoformat(report["started_at"])
    batch_id = report["batch_id"]
    manifests = lake / "_metadata" / "manifests"
    committed = {}
    for path in manifests.glob("ingest_date=*/batch_id=*/manifest.json"):
        batch = json.loads(path.read_text())
        if batch.get("source_type") == "files" and batch["status"] == "SUCCESS":
            for entry in batch["files"]:
                key = (entry["dataset"], entry["sha256"])
                committed[key] = entry

    pending = []
    for relative in SOURCES:
        source = source_root / relative
        data = source.read_bytes()
        digest = checksum(data)
        existing = committed.get((source.stem, digest))
        if existing is not None:
            if checksum((lake / existing["destination"]).read_bytes()) != digest:
                raise ValueError(f"Corrupt bronze file: {existing}")
            report["records_read"][source.stem] = existing["record_count"]
            continue
        count = record_count(source.name, data)
        report["records_read"][source.stem] = count
        pending.append((source, data, digest, count))

    if not pending:
        return None

    partition = Path(f"ingest_date={started.date()}") / f"batch_id={batch_id}"
    entries = []
    for source, data, digest, count in pending:
        dest = lake / "bronze" / "files" / source.stem / partition / source.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as output:
            output.write(data)
        if checksum(dest.read_bytes()) != digest:
            raise ValueError(f"Checksum mismatch: {dest}")
        entries.append(
            {
                "dataset": source.stem,
                "source_file": source.name,
                "source_path": source.relative_to(source_root).as_posix(),
                "destination": dest.relative_to(lake).as_posix(),
                "sha256": digest,
                "record_count": count,
                "ingested_at": datetime.now(timezone.utc).isoformat(),
                "batch_id": batch_id,
            }
        )

    manifest = {
        "batch_id": batch_id,
        "source_type": "files",
        "started_at": started.isoformat(),
        "status": "SUCCESS",
        "files": entries,
    }
    path = manifests / partition / "manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)
    report["records_loaded"].update({e["dataset"]: e["record_count"] for e in entries})
    report["status"] = "SUCCESS"
    return path


if __name__ == "__main__":
    result = land_files(ROOT / "data", ROOT / "lake")
    print(result if result else "All files already verified. No new batch.")
