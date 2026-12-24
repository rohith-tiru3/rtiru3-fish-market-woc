"""Offline S3 integration checks. Install requirements-aws-test.txt first."""

import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

import requests

try:
    from moto import mock_aws
except ImportError:
    mock_aws = None
else:
    from src.ingestion import aws_bronze as bronze, mock_gateway
    from scripts.verify_aws_bronze import verify


@unittest.skipUnless(mock_aws, "requires requirements-aws-test.txt")
class BronzeTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(
            os.environ,
            LAKE_BUCKET="training-bronze",
            API_BASE_URL="",
            GATEWAY_URL="https://gateway.example.invalid",
            LOADER_ARN_PREFIX="arn:aws:sts::123456789012:assumed-role/loader/",
            FAILURE_RATE="0",
            AWS_DEFAULT_REGION="us-east-1",
        )
        env.start()
        self.addCleanup(env.stop)
        aws = mock_aws()
        aws.start()
        self.addCleanup(aws.stop)
        self.lake = bronze.Lake()
        self.lake.s3.create_bucket(Bucket=self.lake.bucket)
        for source in set(bronze.SOURCES) | set(mock_gateway.FIXTURES.values()):
            self.lake.put("incoming/" + source, (Path("data") / source).read_bytes())

        def gateway(session, request, **kwargs):
            self.assertIn("/execute-api/aws4_request", request.headers["Authorization"])
            url = urlsplit(request.url)
            event = {
                "requestContext": {
                    "authorizer": {
                        "iam": {"userArn": os.environ["LOADER_ARN_PREFIX"] + "test"}
                    }
                },
                "rawPath": url.path,
                "queryStringParameters": dict(parse_qsl(url.query)),
            }
            result = mock_gateway.handler(event, None)
            response = requests.Response()
            response.status_code = result["statusCode"]
            response._content = result["body"].encode()
            return response

        transport = patch("requests.Session.send", gateway)
        transport.start()
        self.addCleanup(transport.stop)

    def test_gateway_denies_other_roles(self):
        event = {
            "requestContext": {"authorizer": {"iam": {"userArn": "other"}}},
            "rawPath": "/reviews",
        }
        self.assertEqual(mock_gateway.handler(event, None)["statusCode"], 403)

    @patch("src.ingestion.land_api.time.sleep")
    def test_gateway_preview_and_retry(self, sleep):
        bronze.api_handler({}, None)
        keys = self.keys("bronze/")
        mark = self.lake.read(bronze.WATERMARK)
        with (
            patch.dict(os.environ, FAILURE_RATE="0.05"),
            patch.object(
                mock_gateway.random, "random", side_effect=[0.01] + [0.99] * 20
            ),
        ):
            preview = bronze.api_handler({"preview": True}, None)
        self.assertEqual(preview["status"], "PREVIEW")
        self.assertEqual(preview["retries"], 1)
        self.assertEqual(preview["records_read"]["reviews"], 1800)
        self.assertEqual(keys, self.keys("bronze/"))
        self.assertEqual(mark, self.lake.read(bronze.WATERMARK))
        sleep.assert_called_once_with(1)

    def keys(self, prefix):
        page = self.lake.s3.list_objects_v2(Bucket=self.lake.bucket, Prefix=prefix)
        return sorted(item["Key"] for item in page.get("Contents", []))

    def test_full_load_and_replay(self):
        for handler in (bronze.files_handler, bronze.api_handler):
            report = handler({}, None)
            self.assertEqual(report["status"], "SUCCESS")
            manifest = json.loads(self.lake.read(report["manifest"]))
            for entry in manifest["files"]:
                data = self.lake.read(entry["destination"])
                self.assertEqual(bronze.checksum(data), entry["sha256"])
                if handler == bronze.files_handler:
                    self.assertEqual(data, self.lake.read(entry["origin"]))
            keys = self.keys("bronze/")
            replay = handler({}, None)
            self.assertEqual(replay["status"], "NO_CHANGE")
            self.assertEqual(keys, self.keys("bronze/"))
        self.assertEqual(len(keys), 24)
        result = verify(self.lake.s3, self.lake.bucket)
        self.assertEqual(result["reviews"], 1800)
        self.assertEqual(len(self.keys("_metadata/run_reports/")), 4)
        self.assertEqual(len(self.keys("_metadata/manifests/")), 2)
        self.assertEqual(replay["records_read"]["reviews"], 0)

    def test_increment_and_checkpoint_repair(self):
        first = bronze.api_handler({"as_of": "2025-06-30"}, None)
        self.assertTrue(0 < first["records_loaded"]["reviews"] < 1800)
        original = bronze.Lake.save

        def fail_checkpoint(lake, key, obj, **kwargs):
            if key == bronze.WATERMARK:
                raise OSError("checkpoint unavailable")
            original(lake, key, obj, **kwargs)

        with (
            patch.object(bronze.Lake, "save", fail_checkpoint),
            self.assertRaises(OSError),
        ):
            bronze.api_handler({}, None)
        self.assertEqual(bronze.api_handler({}, None)["status"], "NO_CHANGE")
        rows = [
            row
            for key in self.keys("bronze/api/reviews/")
            for row in json.loads(self.lake.read(key))["data"]
        ]
        self.assertEqual(len(rows), 1800)
        self.assertEqual(len({r["review_id"] for r in rows}), 1800)
        mark = json.loads(self.lake.read(bronze.WATERMARK))
        self.assertEqual(mark["posted_at"], max(r["posted_at"] for r in rows))

    @patch("src.ingestion.land_api.time.sleep")
    @patch("requests.Session.get")
    def test_http_failure_does_not_publish(self, get, sleep):
        os.environ["API_BASE_URL"] = "https://example.invalid"
        unavailable = requests.Response()
        unavailable.status_code = 503
        get.return_value = unavailable
        with self.assertRaises(requests.HTTPError):
            bronze.api_handler({}, None)
        self.assertEqual(get.call_count, 5)
        self.assertEqual(self.keys("bronze/"), [])
        self.assertEqual(self.keys("_metadata/manifests/"), [])
        self.assertEqual(self.keys(bronze.WATERMARK), [])
        (report,) = self.keys("_metadata/run_reports/")
        self.assertEqual(json.loads(self.lake.read(report))["retries"], 4)

    def test_glue_pipeline(self):
        import io
        import tempfile
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import Mock
        from src.orchestration.glue_job import Run

        def invoke(FunctionName, **kwargs):
            handler = {"files": bronze.files_handler, "api": bronze.api_handler}[
                FunctionName
            ]
            return {
                "StatusCode": 200,
                "Payload": io.BytesIO(
                    json.dumps(handler(json.loads(kwargs["Payload"]), None)).encode()
                ),
            }

        for run_id, status, logical_date in (
            ("initial", "SUCCESS", "2025-12-31"),
            ("replay", "NO_CHANGE", "2024-07-06"),
        ):
            with tempfile.TemporaryDirectory() as tmp:
                run = Run(
                    self.lake.s3, self.lake.bucket, run_id, Path(tmp), logical_date
                )
                client = Mock()
                client.invoke.side_effect = invoke
                with ThreadPoolExecutor(2) as pool:
                    futures = [
                        pool.submit(run.ingest, "ingest_" + name, client, name)
                        for name in ("files", "api")
                    ]
                    for future in futures:
                        future.result()
            for stage in (
                "bronze_to_silver",
                "silver_to_gold",
                "run_tests",
                "publish_report",
            ):
                with tempfile.TemporaryDirectory() as tmp:
                    run = Run(
                        self.lake.s3, self.lake.bucket, run_id, Path(tmp), logical_date
                    )
                    getattr(run, stage)()
            report = json.loads(
                self.lake.read(f"_metadata/run_reports/workflow/{run_id}.json")
            )
            self.assertEqual(report["logical_date"], logical_date)
            self.assertIn(f"logical_date={logical_date}/", report["gold_key"])
            for stage in (
                "ingest_files",
                "ingest_api",
                "bronze_to_silver",
                "silver_to_gold",
                "run_tests",
            ):
                self.assertEqual(report[stage]["logical_date"], logical_date)
            if status == "SUCCESS":
                watermark = self.lake.read(bronze.WATERMARK)
                keys = self.keys("bronze/")
                self.assertTrue(keys)
                self.assertTrue(all("ingest_date=2025-12-31/" in k for k in keys))
                for k in self.keys("_metadata/manifests/"):
                    self.assertEqual(
                        json.loads(self.lake.read(k))["logical_date"], logical_date
                    )
            else:
                self.assertEqual(self.lake.read(bronze.WATERMARK), watermark)
                self.assertEqual(self.keys("bronze/"), keys)
            self.assertEqual(report["ingest_files"]["status"], status)
            self.assertEqual(report["ingest_api"]["status"], status)
            self.assertEqual(report["silver_to_gold"]["rows"]["fact_sales"], 16901)
            self.assertEqual(report["silver_to_gold"]["rows"]["fact_reviews"], 1800)
            self.assertEqual(report["run_tests"]["net_sales_gbp"], "725115.99")
            self.assertEqual(report["run_tests"]["status"], "PASSED")
            summary = report["summary"]
            self.assertEqual(summary["tests"], {"passed": 19, "failed": 0})
            self.assertEqual(summary["duration_seconds"], report["duration_seconds"])
            self.assertGreater(summary["duration_seconds"], 0)
            rows = summary["rows"]
            self.assertEqual(rows["bronze"], {"sales": 17005, "reviews": 1800})
            self.assertEqual(
                rows["silver"],
                {
                    "sales": 16901,
                    "reviews": 1800,
                    "sales_duplicates": 101,
                    "sales_rejected": 3,
                },
            )
            self.assertEqual(rows["gold"], report["silver_to_gold"]["rows"])

        # A failed reconciliation leaves evidence and blocks publication.
        with tempfile.TemporaryDirectory() as tmp:
            failed = Run(
                self.lake.s3, self.lake.bucket, "failed", Path(tmp), logical_date
            )
            failed.write(failed.gold, run.read(run.gold))
            failed.save("silver_to_gold", report["silver_to_gold"])
            failed.save("bronze_to_silver", {**report["bronze_to_silver"], "sales": 0})
            with self.assertRaisesRegex(ValueError, "Count mismatch for fact_sales"):
                failed.run_tests()
            result = failed.result("run_tests")
            self.assertEqual((result["passed"], result["failed"]), (18, 1))
            for stage in ("ingest_files", "ingest_api"):
                failed.save(stage, report[stage])
            with self.assertRaisesRegex(ValueError, "has not passed"):
                failed.publish_report()
            self.assertNotIn(
                "_metadata/run_reports/workflow/failed.json", self.keys("_metadata/")
            )

    @patch("time.sleep")
    def test_glue_retry_demo(self, sleep):
        import io
        from unittest.mock import Mock
        from src.orchestration.glue_job import Run

        props = {"retry_demo": "true"}
        glue = Mock()
        glue.get_workflow_run_properties.return_value = {"RunProperties": props}
        glue.put_workflow_run_properties.side_effect = lambda **kw: props.update(
            kw["RunProperties"]
        )

        def invoke(**kwargs):
            try:
                result = bronze.api_handler(json.loads(kwargs["Payload"]), None)
            except requests.HTTPError as error:
                self.assertEqual(error.response.status_code, 503)
                self.assertEqual(self.keys("_metadata/manifests/"), [])
                self.assertEqual(self.keys(bronze.WATERMARK), [])
                self.assertEqual(self.keys("_metadata/workflow/"), [])
                return {
                    "StatusCode": 200,
                    "FunctionError": "Unhandled",
                    "Payload": io.BytesIO(
                        json.dumps({"errorMessage": str(error)}).encode()
                    ),
                }
            return {
                "StatusCode": 200,
                "Payload": io.BytesIO(json.dumps(result).encode()),
            }

        client = Mock()
        client.invoke.side_effect = invoke
        run = Run(self.lake.s3, self.lake.bucket, "test", None, "2024-07-06")
        with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
            run.ingest_api(client, "api", glue, "workflow", 15)
        run.ingest_api(client, "api", glue, "workflow", 15)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [1, 2, 4, 8, 15])
        report = run.result("ingest_api")
        self.assertEqual(report["logical_date"], "2024-07-06")
        self.assertEqual(report["task_attempts"], 2)
        self.assertEqual(report["task_retries"], 1)
        self.assertEqual(report["records_loaded"]["reviews"], 1800)
