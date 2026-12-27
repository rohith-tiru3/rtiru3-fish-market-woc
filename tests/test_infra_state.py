"""Check deployment and repository safeguards without AWS credentials."""

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StateTests(unittest.TestCase):
    def test_local_files_ignored(self):
        paths = [
            "cdk.out/manifest.json",
            ".cdk-build/dependencies",
            ".cdk/cache",
            "cdk.context.json",
            "cdk-outputs-dev.json",
            "lake/_metadata/watermarks/reviews.json",
            "lake-old/bronze/sample.csv",
            "lake-old1/_metadata/checkpoint.json",
            "scratch/sales.duckdb",
            "scratch/sales.duckdb.wal",
            "terraform.tfstate",
            "terraform.tfstate.backup",
        ]
        ignored = subprocess.check_output(
            [
                "git",
                "check-ignore",
                "--no-index",
                "--",
                *paths,
                "cdk.json",
                "src/infra/app.py",
            ],
            cwd=ROOT,
            text=True,
        )
        self.assertCountEqual(ignored.splitlines(), paths)

    def test_no_tracked_state(self):
        tracked = subprocess.check_output(
            [
                "git",
                "ls-files",
                "--",
                "cdk.out/",
                ".cdk-build/",
                ".cdk/",
                "cdk.context.json",
                "cdk-outputs*.json",
                "lake/",
                "lake-old*/**",
                "*.duckdb",
                "*.duckdb.wal",
                "*.tfstate",
                "*.tfstate.*",
            ],
            cwd=ROOT,
            text=True,
        )
        self.assertEqual(tracked, "")

    def test_wrapper_rejects_direct_resource_updates(self):
        for option in ("--hotswap", "--hotswap-fallback", "--watch", "watch"):
            with self.subTest(option=option):
                result = subprocess.run(
                    ["bash", "scripts/cdk.sh", "--help", option],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 2)
                self.assertIn("CloudFormation", result.stderr)
