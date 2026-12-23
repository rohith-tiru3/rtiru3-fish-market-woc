"""Inspect real synthesized templates without requiring an AWS account."""

import json
import subprocess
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
                    "bash",
                    "scripts/cdk.sh",
                    "synth",
                    "--quiet",
                    "--no-lookups",
                    "--output",
                    str(out),
                    "-c",
                    f"environment={stage}",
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
