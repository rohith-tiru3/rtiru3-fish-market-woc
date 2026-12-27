"""Land the running mock API's JSON responses without reserialising them."""

import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import requests

if __package__:
    from .run_report import run_report
else:
    from run_report import run_report

LAKE = Path(__file__).resolve().parents[2] / "lake"
BASE_URL = "http://localhost:8000"
MAX_ATTEMPTS = 5
LOG = logging.getLogger("land_api")


def fetch(session, url, report=None):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = session.get(url, timeout=10)
            response.raise_for_status()
            return response.content
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
            if isinstance(exc, requests.HTTPError) and exc.response.status_code != 503:
                raise
            if attempt == MAX_ATTEMPTS:
                LOG.error("%s failed after %d attempts", url, attempt)
                raise
            delay = 2 ** (attempt - 1)
            LOG.warning(
                "%s failed (%s). Retrying attempt %d/%d in %ds",
                url,
                exc,
                attempt + 1,
                MAX_ATTEMPTS,
                delay,
            )
            if report is not None:
                report["retries"] += 1
            time.sleep(delay)


def write_json(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def review_watermark(lake, batches, path):
    # A successful manifest is the commit point. Repair an interrupted
    # checkpoint update and bootstrap batches written by the original loader.
    saved = json.loads(path.read_text()) if path.exists() else None
    latest = None
    for batch in batches:
        if saved and saved["batch_id"] == batch["batch_id"]:
            stamp = saved["posted_at"]
        elif "reviews_max_posted_at" in batch:
            stamp = batch["reviews_max_posted_at"]
        else:
            stamp = None
            for entry in batch["files"]:
                if entry["dataset"] != "reviews":
                    continue
                data = (lake / entry["destination"]).read_bytes()
                if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                    raise ValueError("Corrupt review page during watermark recovery")
                for review in json.loads(data)["data"]:
                    stamp = max(stamp or "", review["posted_at"])
        if stamp and (latest is None or stamp > latest["posted_at"]):
            latest = {"posted_at": stamp, "batch_id": batch["batch_id"]}
    if latest and latest != saved:
        write_json(path, latest)
    return latest["posted_at"] if latest else None


def responses(session, base_url, since, report):
    for dataset in ("fish", "prices", "reviews"):
        page = 1
        total = None
        received = 0
        while True:
            url = f"{base_url}/{dataset}"
            filename = "response.json"
            if dataset == "reviews":
                params = {"since": since} if since else {}
                url += "?" + urlencode({**params, "page": page, "page_size": 100})
                filename = f"page_{page:06d}.json"
            data = fetch(session, url, report)
            body = json.loads(data)
            if not isinstance(body["data"], list):
                raise ValueError(f"Invalid data from {url}")
            count = len(body["data"])
            yield dataset, url, filename, data, body["data"]
            if dataset != "reviews":
                break
            if total is None:
                total = body["total"]
            if body["page"] != page or body["total"] != total:
                raise ValueError(f"Inconsistent review pagination at {url}")
            received += count
            next_page = body["next_page"]
            if next_page is None:
                if received != total:
                    raise ValueError(f"Received {received} of {total} reviews")
                break
            if type(next_page) is not int or next_page <= page or not count:
                raise ValueError(f"Invalid next_page at {url}")
            page = next_page


def land_api(lake=LAKE, base_url=BASE_URL):
    with run_report(lake, "api", ("fish", "prices", "reviews")) as report:
        return _land_api(lake, base_url, report)


def _land_api(lake, base_url, report):
    started = datetime.fromisoformat(report["started_at"])
    batch_id = report["batch_id"]
    partition = Path(f"ingest_date={started.date()}") / f"batch_id={batch_id}"
    manifests = lake / "_metadata" / "manifests"
    previous = {}
    batches = []
    checkpoint = lake / "_metadata" / "watermarks" / "reviews.json"
    for path in manifests.glob("ingest_date=*/batch_id=*/manifest.json"):
        manifest = json.loads(path.read_text())
        if manifest.get("source_type") == "api" and manifest["status"] == "SUCCESS":
            batches.append(manifest)
            for entry in manifest["files"]:
                previous[entry["url"], entry["sha256"]] = entry

    # The mock dataset fits in memory. Validate all pages before publishing files.
    since = review_watermark(lake, batches, checkpoint)
    LOG.info("Requesting reviews since %s", since or "the beginning")
    latest = None
    pending = []
    totals = report["records_read"]
    with requests.Session() as session:
        for dataset, url, name, data, rows in responses(
            session, base_url, since, report
        ):
            count = len(rows)
            totals[dataset] += count
            if dataset == "reviews":
                if not rows:
                    continue
                for row in rows:
                    stamp = row["posted_at"]
                    datetime.fromisoformat(stamp)
                    if since and stamp <= since:
                        raise ValueError("Review outside requested incremental window")
                    latest = max(latest or "", stamp)
            digest = hashlib.sha256(data).hexdigest()
            existing = previous.get((url, digest))
            if existing:
                if (lake / existing["destination"]).read_bytes() != data:
                    raise ValueError(f"Corrupt bronze response for {url}")
                continue
            dest = Path("bronze/api") / dataset / partition / name
            entry = {
                "dataset": dataset,
                "url": url,
                "destination": dest.as_posix(),
                "sha256": digest,
                "ingested_at": datetime.now(timezone.utc).isoformat(),
                "batch_id": batch_id,
                "record_count": count,
            }
            pending.append((entry, data))

    LOG.info("Records received: %s. Retries: %d", totals, report["retries"])
    if not pending:
        LOG.info("All responses already landed. No new batch.")
        return None

    for entry, data in pending:
        target = lake / entry["destination"]
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as output:
            output.write(data)
        if target.read_bytes() != data:
            raise ValueError(f"Failed byte verification for {target}")

    manifest = {
        "source_type": "api",
        "batch_id": batch_id,
        "started_at": started.isoformat(),
        "status": "SUCCESS",
        "reviews_since": since,
        "reviews_max_posted_at": latest,
        "records_received": totals,
        "retries": report["retries"],
        "files": [entry for entry, _ in pending],
    }
    path = manifests / partition / "manifest.json"
    write_json(path, manifest)
    for entry, _ in pending:
        report["records_loaded"][entry["dataset"]] += entry["record_count"]
    if latest:
        write_json(checkpoint, {"posted_at": latest, "batch_id": batch_id})
    LOG.info("Saved %d responses. Manifest: %s", len(pending), path)
    report["status"] = "SUCCESS"
    return path


if __name__ == "__main__":
    log_dir = LAKE / "_metadata" / "run_reports"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(log_dir / "api.log")],
    )
    land_api()
