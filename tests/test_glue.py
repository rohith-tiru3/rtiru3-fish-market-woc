"""Check the deployed graph definition and the packaged Python shell entry point."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import yaml

from scripts.package_glue import package
from src.orchestration.glue_job import Run, logical_date_for


class WorkflowTests(unittest.TestCase):
    def test_dependencies(self):
        resources = yaml.load(
            Path("template.yaml").read_text(), Loader=yaml.BaseLoader
        )["Resources"]
        jobs = {
            name: r["Properties"]["DefaultArguments"]["--stage"]
            for name, r in resources.items()
            if r["Type"] == "AWS::Glue::Job"
        }
        for name in jobs:
            self.assertEqual(
                resources[name]["Properties"]["DefaultArguments"]["--workflow"],
                "MarketWorkflow",
            )
        api = resources["ApiJob"]["Properties"]
        self.assertEqual(api["MaxRetries"], "2")
        self.assertEqual(api["DefaultArguments"]["--retry_delay"], "15")
        self.assertEqual(api["DefaultArguments"]["--workflow"], "MarketWorkflow")
        graph = {}
        for item in resources.values():
            if item["Type"] != "AWS::Glue::Trigger":
                continue
            trigger = item["Properties"]
            self.assertEqual(trigger["WorkflowName"], "MarketWorkflow")
            parents = set()
            if trigger["Type"] == "CONDITIONAL":
                self.assertEqual(trigger["StartOnCreation"], "true")
                self.assertEqual(trigger["Predicate"]["Logical"], "AND")
                for rule in trigger["Predicate"]["Conditions"]:
                    self.assertEqual(rule["State"], "SUCCEEDED")
                    parents.add(jobs[rule["JobName"]])
            else:
                self.assertEqual(trigger["Type"], "ON_DEMAND")
                self.assertEqual(len(trigger["Actions"]), 2)
            for action in trigger["Actions"]:
                stage = jobs[action["JobName"]]
                self.assertNotIn(stage, graph)
                graph[stage] = parents
        self.assertEqual(
            graph,
            {
                "ingest_files": set(),
                "ingest_api": set(),
                "bronze_to_silver": {"ingest_files", "ingest_api"},
                "silver_to_gold": {"bronze_to_silver"},
                "run_tests": {"silver_to_gold"},
                "publish_report": {"run_tests"},
            },
        )

    def test_workflow_calendar(self):
        from datetime import datetime

        glue = Mock()
        props = {}
        glue.get_workflow_run.return_value = {
            "Run": {
                "WorkflowRunProperties": props,
                "StartedOn": datetime.fromisoformat("2026-07-05T23:30:00+00:00"),
            }
        }
        self.assertEqual(logical_date_for(glue, "pipeline", "run"), "2024-07-06")
        props["logical_date"] = "2024-02-29"
        self.assertEqual(logical_date_for(glue, "pipeline", "run"), "2024-02-29")
        for invalid in ("2025-02-29", "20240706", "../../bad", ""):
            props["logical_date"] = invalid
            with self.assertRaises(ValueError):
                logical_date_for(glue, "pipeline", "run")

    def test_reject_mismatched_stage_date(self):
        from io import BytesIO

        s3 = Mock()
        s3.get_object.return_value = {"Body": BytesIO(b'{"logical_date":"2024-07-05"}')}
        run = Run(s3, "bucket", "test", None, "2024-07-06")
        with self.assertRaisesRegex(ValueError, "Logical date mismatch"):
            run.publish_report()
        s3.put_object.assert_not_called()

    def test_package(self):
        source = package()
        compile(source, "glue_job.py", "exec")
        self.assertIn("src/transformation/gold_reports.sql", source)
        self.assertNotIn("SOURCES = {}", source)

    def test_failed_lambda(self):
        client = Mock()
        client.invoke.return_value = {"StatusCode": 200, "FunctionError": "Unhandled"}
        with tempfile.TemporaryDirectory() as tmp:
            run = Run(Mock(), "bucket", "test", Path(tmp), "2024-07-06")
            with self.assertRaisesRegex(RuntimeError, "invocation failed"):
                run.ingest("ingest_api", client, "mock")
            run.s3.put_object.assert_not_called()
