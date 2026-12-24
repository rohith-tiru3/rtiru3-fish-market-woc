import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

import requests

from src.ingestion import land_api


def response(status=200, **fields):
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps({"data": [], **fields}).encode()
    return result


@patch("src.ingestion.land_api.time.sleep")
@patch("requests.Session.get")
class ApiTests(unittest.TestCase):
    def test_retry_and_follow_next_page(self, get, sleep):
        get.side_effect = [
            response(),
            response(),
            response(
                page=1,
                total=2,
                data=[{"posted_at": "2025-01-02T00:00:00"}],
                next_page=3,
            ),
            response(503),
            response(
                page=3,
                total=2,
                data=[{"posted_at": "2025-01-01T00:00:00"}],
                next_page=None,
            ),
        ]
        with TemporaryDirectory() as tmp, self.assertLogs("land_api", "WARNING") as log:
            path = land_api.land_api(Path(tmp))
            manifest = json.loads(path.read_text())
            self.assertEqual(manifest["records_received"]["reviews"], 2)
            self.assertEqual(manifest["retries"], 1)
            (report_path,) = Path(tmp).glob("_metadata/run_reports/*.json")
            report = json.loads(report_path.read_text())
            self.assertEqual(report["batch_id"], manifest["batch_id"])
            self.assertEqual(report["status"], "SUCCESS")
            self.assertEqual(report["records_loaded"]["reviews"], 2)
            self.assertEqual(report["retries"], 1)
            self.assertGreaterEqual(report["duration_seconds"], 0)
            self.assertIn("page=3", log.output[0])
            self.assertEqual(get.call_args_list[-2], get.call_args_list[-1])
            sleep.assert_called_once_with(1)

    def test_exhaustion_leaves_no_partial_batch(self, get, sleep):
        get.side_effect = [response(), response()] + [response(503)] * 5
        with TemporaryDirectory() as tmp, self.assertLogs("land_api", "WARNING") as log:
            with self.assertRaises(requests.HTTPError):
                land_api.land_api(Path(tmp))
            self.assertEqual(sleep.call_args_list, [call(n) for n in (1, 2, 4, 8)])
            self.assertEqual(len(log.output), 5)
            self.assertFalse((Path(tmp) / "bronze").exists())
            self.assertFalse((Path(tmp) / "_metadata/manifests").exists())
            (report_path,) = Path(tmp).glob("_metadata/run_reports/*.json")
            report = json.loads(report_path.read_text())
            self.assertEqual(report["status"], "FAILED")
            self.assertEqual(report["retries"], 4)
            self.assertEqual(sum(report["records_loaded"].values()), 0)

    def test_no_retry_on_bad_request(self, get, sleep):
        get.return_value = response(400)
        with self.assertRaises(requests.HTTPError):
            land_api.fetch(requests.Session(), "http://localhost:8000/fish")
        sleep.assert_not_called()

    def test_incremental_failure_retry_and_empty_run(self, get, sleep):
        first = "2025-06-30T10:00:00"
        last = "2025-12-31T11:00:00"
        initial = response(page=1, total=1, data=[{"posted_at": first}], next_page=None)
        page1 = response(page=1, total=2, data=[{"posted_at": last}], next_page=2)
        page2 = response(
            page=2, total=2, data=[{"posted_at": "2025-07-01T10:00:00"}], next_page=None
        )
        with TemporaryDirectory() as tmp:
            lake = Path(tmp)
            mark = lake / "_metadata/watermarks/reviews.json"
            get.side_effect = [response(), response(), initial]
            land_api.land_api(lake)
            self.assertEqual(json.loads(mark.read_text())["posted_at"], first)
            get.side_effect = [response(), response(), page1] + [response(503)] * 5
            with (
                self.assertLogs("land_api", "WARNING"),
                self.assertRaises(requests.HTTPError),
            ):
                land_api.land_api(lake)
            self.assertEqual(json.loads(mark.read_text())["posted_at"], first)
            self.assertEqual(len(list(lake.rglob("page_*.json"))), 1)
            get.side_effect = [response(), response(), page1, page2]
            land_api.land_api(lake)
            for request in get.call_args_list[-2:]:
                self.assertIn("since=2025-06-30T10%3A00%3A00", request.args[0])
            self.assertEqual(json.loads(mark.read_text())["posted_at"], last)
            mark.unlink()
            get.side_effect = [
                response(),
                response(),
                response(page=1, total=0, next_page=None),
            ]
            self.assertIsNone(land_api.land_api(lake))
            self.assertIn("since=2025-12-31T11%3A00%3A00", get.call_args.args[0])
            self.assertEqual(json.loads(mark.read_text())["posted_at"], last)
            self.assertEqual(len(list(lake.rglob("page_*.json"))), 3)
