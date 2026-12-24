"""Backfill verification checks, with no AWS calls."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

import duckdb

from scripts.backfill_glue import Backfill, compare_tables, dates


class BackfillTests(unittest.TestCase):
    def test_inclusive_dates(self):
        self.assertEqual(
            dates(date(2024, 2, 28), date(2024, 3, 1)),
            ["2024-02-28", "2024-02-29", "2024-03-01"],
        )
        with self.assertRaises(ValueError):
            dates(date(2024, 7, 7), date(2024, 7, 5))

    def test_duplicate_substitution_even_when_totals_match(self):
        # Same count, distinct values and total. Only the multiplicities differ.
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.db", Path(tmp) / "b.db"
            for path, keys in [(a, [1, 1, 2]), (b, [1, 2, 2])]:
                with duckdb.connect(str(path)) as db:
                    db.execute("CREATE SCHEMA gold")
                    db.execute(
                        "CREATE TABLE gold.sales AS SELECT unnest(?) AS id, 5 AS amount",
                        [keys],
                    )
            self.assertEqual(
                compare_tables(a, b, "gold", ["sales"]), {"gold.sales": [1, 1]}
            )

    def test_rejection_time_only_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.db", Path(tmp) / "b.db"
            for i, path in enumerate((a, b)):
                with duckdb.connect(str(path)) as db:
                    db.execute("CREATE SCHEMA silver")
                    db.execute(
                        "CREATE TABLE silver.sales_rejected AS SELECT ? AS rejected_at, 'bad date' AS reason",
                        [i],
                    )
            self.assertEqual(
                compare_tables(a, b, "silver", ["sales_rejected"]),
                {"silver.sales_rejected": [0, 0]},
            )
            with duckdb.connect(str(b)) as db:
                db.execute("UPDATE silver.sales_rejected SET reason='other'")
            self.assertEqual(
                compare_tables(a, b, "silver", ["sales_rejected"]),
                {"silver.sales_rejected": [1, 1]},
            )

    @patch("scripts.backfill_glue.time.sleep")
    def test_waits_through_temporary_completion(self, sleep):
        runner = Backfill.__new__(Backfill)
        runner.glue = Mock()
        runner.workflow = "test"
        runner.glue.get_workflow_run.side_effect = [
            {
                "Run": {
                    "Status": "COMPLETED",
                    "Statistics": {"SucceededActions": n, "TotalActions": 6},
                    "Graph": {"Nodes": []},
                    "WorkflowRunProperties": {"logical_date": "2024-07-05"},
                }
            }
            for n in (2, 6)
        ]
        runner.wait("run", "2024-07-05")
        sleep.assert_called_once()

    @patch("scripts.backfill_glue.compare", return_value={})
    def test_resume_does_not_start_another_run(self, compare):
        runner = Backfill.__new__(Backfill)
        runner.workflow = "test"
        runner.starter = Mock()
        runner.starter.start_workflow_run.return_value = {"RunId": "new"}
        state = {"objects": {}, "watermark": {"posted_at": "2025-01-01"}}
        runner.state = Mock(return_value=state)
        runner.snapshot = Mock(
            return_value={
                "run_tests": {"net_sales_gbp": "1.00"},
                "ingest_files": {"records_loaded": {}},
                "ingest_api": {"records_loaded": {}},
                "silver_to_gold": {"rows": {}},
                "bronze_to_silver": {"sales_rejected": 0, "sales_duplicates": 0},
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            days = ["2024-07-05", "2024-07-06"]
            (folder / "initial.json").write_text(json.dumps(state))
            (folder / days[0]).write_text("previous")
            with self.assertRaisesRegex(ValueError, "No saved run"):
                runner.verify("normal", days, folder, False)
            runner.starter.start_workflow_run.assert_not_called()
            runner.verify("normal", days, folder, True)
            runner.verify("normal", days, folder, True)
            runner.starter.start_workflow_run.assert_called_once_with(
                Name="test", RunProperties={"logical_date": days[1]}
            )
            runner.state.return_value = {"objects": {"extra": "etag"}}
            with self.assertRaisesRegex(ValueError, "watermark changed"):
                runner.verify("normal", days, folder, False)

    @patch("scripts.backfill_glue.time.sleep")
    def test_retry_only_when_slot_busy(self, sleep):
        runner = Backfill.__new__(Backfill)
        runner.workflow = "test"
        runner.starter = Mock()
        runner.starter.exceptions.ConcurrentRunsExceededException = BlockingIOError
        start = runner.starter.start_workflow_run
        start.side_effect = [BlockingIOError(), {"RunId": "ok"}, TimeoutError()]
        self.assertEqual(runner.start("2024-07-06"), "ok")
        with self.assertRaises(TimeoutError):
            runner.start("2024-07-07")
        sleep.assert_called_once_with(15)
