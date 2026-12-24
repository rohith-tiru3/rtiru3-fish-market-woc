"""Exercise the packaged Glue entry point without contacting AWS."""

import io
import json
import unittest
from contextlib import redirect_stderr
from unittest.mock import Mock, patch

from scripts.package_glue import package


class AlertTests(unittest.TestCase):
    def setUp(self):
        module = {"__name__": "packaged_job"}
        exec(compile(package(), "glue_job.py", "exec"), module)
        self.main = module["main"]
        self.argv = [
            "glue_job.py",
            "--stage",
            "ingest_api",
            "--workflow",
            "demo",
            "--WORKFLOW_RUN_ID",
            "wr_demo",
            "--bucket",
            "demo",
            "--function",
            "demo",
        ]
        self.client = Mock()
        self.client.get_workflow_run.return_value = {
            "Run": {"WorkflowRunProperties": {"logical_date": "2024-07-06"}}
        }
        self.client.get_workflow_run_properties.return_value = {
            "RunProperties": {"retry_demo": "true"}
        }
        self.stderr = io.StringIO()

    def run_job(self):
        with (
            patch("sys.argv", self.argv),
            patch("boto3.client", return_value=self.client),
            redirect_stderr(self.stderr),
        ):
            self.main()

    def test_failed_attempt(self):
        self.client.invoke.return_value = {
            "FunctionError": "Unhandled",
            "Payload": io.BytesIO(b'{"errorMessage":"503 private URL"}'),
        }
        with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
            self.run_job()
        alert = json.loads(self.stderr.getvalue())
        self.assertEqual(alert.pop("timestamp")[-6:], "+00:00")
        self.assertEqual(
            alert,
            {
                "event": "glue_task_failed",
                "severity": "ERROR",
                "status": "FAILED",
                "stage": "ingest_api",
                "workflow": "demo",
                "workflow_run_id": "wr_demo",
                "logical_date": "2024-07-06",
                "error_type": "RuntimeError",
            },
        )
        print(self.stderr.getvalue().strip())

    def test_date_lookup_failure(self):
        self.client.get_workflow_run.side_effect = TimeoutError("private URL")
        with self.assertRaises(TimeoutError):
            self.run_job()
        self.assertIsNone(json.loads(self.stderr.getvalue())["logical_date"])
        self.assertNotIn("private URL", self.stderr.getvalue())

    def test_success_is_quiet(self):
        self.client.invoke.return_value = {
            "StatusCode": 200,
            "Payload": io.BytesIO(
                b'{"status":"NO_CHANGE","logical_date":"2024-07-06"}'
            ),
        }
        self.run_job()
        self.assertEqual(self.stderr.getvalue(), "")
