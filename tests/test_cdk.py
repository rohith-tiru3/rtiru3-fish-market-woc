"""Inspect real synthesized templates without requiring an AWS account."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(
    Path(".cdk-build/dependencies").exists(), "run bash scripts/setup_cdk.sh"
)
class PlatformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.templates = {}
        for stage in ("dev", "demo"):
            out = Path(cls.directory.name) / stage
            subprocess.run(
                [
                    sys.executable,
                    "scripts/platform.py",
                    "synth",
                    stage,
                    "--output",
                    str(out),
                ],
                check=True,
            )
            cls.templates[stage] = json.loads(
                (out / f"fish-market-{stage}.template.json").read_text()
            )
        cls.resources = cls.templates["dev"]["Resources"]

    def by_type(self, kind):
        return [
            r["Properties"]
            for r in self.resources.values()
            if r["Type"] == "AWS::" + kind
        ]

    def test_storage(self):
        (bucket,) = self.by_type("S3::Bucket")
        self.assertTrue(all(bucket["PublicAccessBlockConfiguration"].values()))
        self.assertEqual(bucket["VersioningConfiguration"]["Status"], "Enabled")
        self.assertIn("AES256", json.dumps(bucket["BucketEncryption"]))
        (policy,) = self.by_type("S3::BucketPolicy")
        rules = {r.get("Sid"): r for r in policy["PolicyDocument"]["Statement"]}
        for layer, writers in {
            "Bronze": ["FileLoader", "ApiLoader"],
            "Silver": ["SilverPrices", "SilverJob"],
            "Gold": ["GoldJob"],
        }.items():
            rule = rules["Only" + layer + "PipelineWrites"]
            self.assertEqual(rule["Effect"], "Deny")
            self.assertIn("/" + layer.lower() + "/*", json.dumps(rule["Resource"]))
            roles = rule["Condition"]["ArnNotEquals"]["aws:PrincipalArn"]
            self.assertEqual(len(roles), len(writers))
            for name in writers:
                self.assertIn(name + "Role", json.dumps(roles))

    def test_least_privilege(self):
        self.assertEqual(len(self.by_type("IAM::Role")), 10)
        for policy in self.by_type("IAM::Policy"):
            role = policy["Roles"][0]["Ref"]
            for statement in policy["PolicyDocument"]["Statement"]:
                self.assertNotEqual(statement["Resource"], "*")
                self.assertNotIn("*", json.dumps(statement["Action"]))
                if "s3:PutObject" in statement["Action"]:
                    for layer, allowed in {
                        "bronze": ("ApiLoader", "FileLoader"),
                        "silver": ("SilverPrices", "SilverJob"),
                        "gold": ("GoldJob",),
                    }.items():
                        if "/" + layer + "/" in json.dumps(statement["Resource"]):
                            self.assertTrue(role.startswith(allowed))
                if "lambda:InvokeFunction" in statement["Action"]:
                    self.assertTrue(role.startswith(("ApiJob", "FilesJob")))
        self.assertEqual(
            self.by_type("ApiGatewayV2::Route")[0]["AuthorizationType"], "AWS_IAM"
        )

    def test_budget(self):
        (resource,) = self.by_type("Budgets::Budget")
        self.assertEqual(resource["Budget"]["TimeUnit"], "MONTHLY")
        self.assertEqual(
            resource["Budget"]["BudgetLimit"],
            {"Amount": {"Ref": "BudgetUSD"}, "Unit": "USD"},
        )
        params = self.templates["dev"]["Parameters"]
        self.assertEqual(params["BudgetUSD"]["Default"], 30)
        self.assertTrue(params["BudgetEmail"]["NoEcho"])
        alerts = resource["NotificationsWithSubscribers"]
        self.assertEqual([a["Notification"]["Threshold"] for a in alerts], [50, 90])
        for a in alerts:
            self.assertEqual(a["Notification"]["NotificationType"], "ACTUAL")
            self.assertEqual(a["Notification"]["ThresholdType"], "PERCENTAGE")
            self.assertEqual(
                a["Subscribers"],
                [{"SubscriptionType": "EMAIL", "Address": {"Ref": "BudgetEmail"}}],
            )

    def test_workflow(self):
        jobs = self.by_type("Glue::Job")
        self.assertEqual(len(jobs), 6)
        self.assertEqual(len(self.by_type("Lambda::Function")), 4)
        self.assertEqual(self.resources["ApiJob"]["Properties"]["MaxRetries"], 2)
        self.assertEqual(
            self.resources["ApiJob"]["Properties"]["DefaultArguments"]["--retry_delay"],
            "15",
        )
        graph = {}
        for trigger in self.by_type("Glue::Trigger"):
            parents = set()
            if trigger["Type"] == "CONDITIONAL":
                predicate = trigger["Predicate"]
                self.assertEqual(predicate["Logical"], "AND")
                for condition in predicate["Conditions"]:
                    self.assertEqual(condition["State"], "SUCCEEDED")
                    parents.add(condition["JobName"]["Ref"])
            else:
                self.assertEqual(trigger["Type"], "ON_DEMAND")
                self.assertEqual(len(trigger["Actions"]), 2)
            for action in trigger["Actions"]:
                graph[action["JobName"]["Ref"]] = parents
        self.assertEqual(
            graph,
            {
                "FilesJob": set(),
                "ApiJob": set(),
                "SilverJob": {"FilesJob", "ApiJob"},
                "GoldJob": {"SilverJob"},
                "TestsJob": {"GoldJob"},
                "ReportJob": {"TestsJob"},
            },
        )

    def test_disposable_only_for_teardown(self):
        out = Path(self.directory.name) / "teardown"
        command = [
            "bash",
            "scripts/cdk.sh",
            "synth",
            "--quiet",
            "--no-lookups",
            "--output",
            str(out),
            "-c",
            "disposable=true",
        ]
        denied = subprocess.run(command, capture_output=True, text=True)
        self.assertNotEqual(denied.returncode, 0)
        self.assertIn("Disposable mode is reserved", denied.stderr + denied.stdout)
        subprocess.run([*command, "-c", "environment=teardown"], check=True)
        disposable = json.loads(
            (out / "fish-market-teardown.template.json").read_text()
        )
        resources = disposable["Resources"]
        self.assertEqual(set(resources), set(self.resources))
        for resource in resources.values():
            self.assertEqual(resource.get("DeletionPolicy", "Delete"), "Delete")
        for stage in ("dev", "demo"):
            for resource in self.templates[stage]["Resources"].values():
                if resource["Type"] in ("AWS::Glue::Database", "AWS::S3::Bucket"):
                    self.assertEqual(resource["DeletionPolicy"], "Retain")

    def test_isolation(self):
        for stage, template in self.templates.items():
            r = template["Resources"]
            self.assertEqual(
                r["SilverDatabase"]["Properties"]["DatabaseInput"]["Name"],
                f"fish_market_{stage}_silver",
            )
            self.assertEqual(
                r["PricingQueries"]["Properties"]["Name"],
                f"fish-market-{stage}-pricing",
            )
            self.assertEqual(
                r["MarketWorkflow"]["Properties"]["Name"],
                f"fish-market-{stage}-pipeline",
            )
            for k in (
                "LakeBucket",
                "PipelineWorkflow",
                "BronzeLocation",
                "SilverLocation",
                "GoldLocation",
            ):
                self.assertIn(k, template["Outputs"])
            self.assertNotIn("fish-market-bronze", json.dumps(template))

    def test_retention_and_budget_order(self):
        for resource in self.resources.values():
            if resource["Type"] in ("AWS::S3::Bucket", "AWS::Glue::Database"):
                self.assertEqual(resource["DeletionPolicy"], "Retain")
                self.assertEqual(resource["UpdateReplacePolicy"], "Retain")
            if resource["Type"] == "AWS::S3::Bucket":
                self.assertIn("MonthlyBudget", resource["DependsOn"])

    def test_task_permissions(self):
        policies = {
            policy["Roles"][0]["Ref"]: policy["PolicyDocument"]["Statement"]
            for policy in self.by_type("IAM::Policy")
        }
        for key, role in self.resources.items():
            if role["Type"] != "AWS::IAM::Role":
                continue
            props = role["Properties"]
            self.assertFalse(props.get("ManagedPolicyArns"))
            trust = props["AssumeRolePolicyDocument"]["Statement"]
            self.assertEqual(len(trust), 1)
            service = "glue" if "JobRole" in key else "lambda"
            self.assertEqual(
                trust[0]["Principal"], {"Service": service + ".amazonaws.com"}
            )
            statements = policies[key]
            if key.startswith("ReportJob"):
                reads = json.dumps(
                    [s["Resource"] for s in statements if "s3:GetObject" in s["Action"]]
                )
                for stage in (
                    "ingest_files",
                    "ingest_api",
                    "bronze_to_silver",
                    "silver_to_gold",
                    "run_tests",
                ):
                    self.assertIn("/_metadata/workflow/*/" + stage + ".json", reads)
                for prefix in (
                    "/bronze/",
                    "/silver/",
                    "/gold/",
                    "/_metadata/workflow/*/*",
                ):
                    self.assertNotIn(prefix, reads)
            if key.startswith("ApiLoader"):
                listing = [s for s in statements if s["Action"] == "s3:ListBucket"]
                self.assertEqual(len(listing), 1)
                self.assertCountEqual(
                    listing[0]["Condition"]["StringLike"]["s3:prefix"],
                    ["_metadata/manifests/api/", "_metadata/watermarks/reviews.json"],
                )

    def test_custom_target(self):
        out = Path(self.directory.name) / "custom"
        subprocess.run(
            [
                sys.executable,
                "scripts/platform.py",
                "synth",
                "demo",
                "--prefix",
                "coastal",
                "--region",
                "eu-west-1",
                "--output",
                str(out),
            ],
            check=True,
        )
        assembly = json.loads((out / "manifest.json").read_text())
        stack = assembly["artifacts"]["coastal-demo"]
        self.assertTrue(stack["environment"].endswith("/eu-west-1"))
        template = json.loads((out / "coastal-demo.template.json").read_text())
        self.assertEqual(
            template["Resources"]["MarketWorkflow"]["Properties"]["Name"],
            "coastal-demo-pipeline",
        )


class TargetTests(unittest.TestCase):
    def test_invalid_targets(self):
        from src.infra.target import stack_name

        for args in (
            ("fish-market", "bronze", "eu-west-2"),
            ("../lake", "dev", "eu-west-2"),
            ("fish-market", "dev", "../other"),
        ):
            with self.assertRaises(ValueError):
                stack_name(*args)

    def test_deploy_arguments(self):
        from unittest.mock import patch
        from scripts import platform

        with (
            patch.dict("os.environ", {"BUDGET_EMAIL": "test@example.com"}, clear=True),
            patch.object(
                sys, "argv", ["platform.py", "deploy", "demo", "--profile", "training"]
            ),
            patch.object(platform.subprocess, "run") as run,
        ):
            run.return_value.returncode = 0
            self.assertEqual(platform.main(), 0)
            command = run.call_args.args[0]
            self.assertEqual(command[2:4], ["deploy", "fish-market-demo"])
            for arg in (
                "prefix=fish-market",
                "environment=demo",
                "region=eu-west-2",
                "BudgetEmail=test@example.com",
            ):
                self.assertIn(arg, command)
            self.assertEqual(run.call_args.kwargs["env"]["AWS_PROFILE"], "training")
