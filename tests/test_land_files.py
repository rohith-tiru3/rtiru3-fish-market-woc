import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.ingestion.land_files import ROOT, land_files


class FileReportTests(unittest.TestCase):
    def test_load_then_replay(self):
        with TemporaryDirectory() as tmp:
            lake = Path(tmp)
            manifest = json.loads(land_files(ROOT / "data", lake).read_text())
            self.assertIsNone(land_files(ROOT / "data", lake))
            reports = [
                json.loads(path.read_text())
                for path in lake.glob("_metadata/run_reports/*.json")
            ]
            self.assertEqual(len(reports), 2)
            first, second = sorted(reports, key=lambda r: r["status"] != "SUCCESS")
            self.assertEqual(first["batch_id"], manifest["batch_id"])
            counts = {e["dataset"]: e["record_count"] for e in manifest["files"]}
            self.assertEqual(counts["customer_reviews"], 1800)
            copies = list(
                (lake / "bronze/files/customer_reviews").glob(
                    "ingest_date=*/batch_id=*/customer_reviews.jsonl"
                )
            )
            self.assertEqual(len(copies), 1)
            self.assertEqual(
                copies[0].read_bytes(),
                (ROOT / "data/raw/customer_reviews.jsonl").read_bytes(),
            )
            self.assertEqual(first["records_loaded"], counts)
            self.assertEqual(second["records_read"], counts)
            self.assertEqual(second["status"], "NO_CHANGE")
            self.assertEqual(sum(second["records_loaded"].values()), 0)
            self.assertEqual(second["retries"], 0)
