"""Run both loaders twice against unchanged inputs and check the local lake."""

import hashlib
import json
import logging
from pathlib import Path
from tempfile import TemporaryDirectory

from land_api import LAKE, land_api
from land_files import ROOT, land_files


def snapshot(lake):
    objects = {
        p.relative_to(lake).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (lake / "bronze").rglob("*")
        if p.is_file()
    }
    seen = set()
    destinations = set()
    reviews = set()
    metadata = {}
    manifests = lake / "_metadata" / "manifests"
    for path in manifests.glob("ingest_date=*/batch_id=*/manifest.json"):
        raw = path.read_bytes()
        metadata[path] = raw
        batch = json.loads(raw)
        if batch["status"] != "SUCCESS":
            continue
        for entry in batch["files"]:
            dest = entry["destination"]
            key = (batch["source_type"], entry["dataset"], entry["sha256"])
            if dest in destinations or key in seen:
                raise ValueError(f"Duplicate committed object: {dest}")
            if objects.get(dest) != entry["sha256"]:
                raise ValueError(f"Missing or changed object: {dest}")
            destinations.add(dest)
            seen.add(key)
            if key[:2] == ("api", "reviews"):
                rows = json.loads((lake / dest).read_bytes())["data"]
                for row in rows:
                    if row["review_id"] in reviews:
                        raise ValueError(f"Duplicate review in {dest}")
                    reviews.add(row["review_id"])
    if destinations != objects.keys():
        raise ValueError("Found uncommitted bronze files")
    watermark = lake / "_metadata/watermarks/reviews.json"
    if watermark.exists():
        metadata[watermark] = watermark.read_bytes()
    print(
        f"{len(objects)} bronze files, {len(metadata) - int(watermark.exists())} manifests, "
        f"{len(reviews)} unique reviews",
        flush=True,
    )
    return objects, metadata


def check(lake):
    print(f"Before ({lake})", flush=True)
    before = snapshot(lake)
    for run in (1, 2):
        print(f"Run {run}", flush=True)
        files = land_files(ROOT / "data", lake)
        api = land_api(lake)
        after = snapshot(lake)
        print(
            f"New batches: files={int(bool(files))}, api={int(bool(api))}", flush=True
        )
        if run == 2 and (before != after or files or api):
            raise ValueError("Second run changed bronze, manifests or watermark")
        before = after


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    check(LAKE)
    with TemporaryDirectory() as temp:
        check(Path(temp))
