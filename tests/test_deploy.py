"""Verify merge and deployment safeguards without using GitHub or AWS."""

import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts import platform


class DeploymentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = yaml.load(
            Path(".github/workflows/deploy-dev.yml").read_text(), Loader=yaml.BaseLoader
        )
        cls.jobs = cls.workflow["jobs"]

    def test_boundaries(self):
        self.assertEqual(self.workflow["on"], {"push": {"branches": ["main"]}})
        verify = self.jobs["verify"]
        self.assertNotIn("id-token", verify["permissions"])
        self.assertNotIn("secrets.", json.dumps(verify))
        deploy = self.jobs["deploy"]
        self.assertEqual(deploy["needs"], "verify")
        self.assertEqual(deploy["if"], "needs.verify.outputs.merged == 'true'")
        self.assertEqual(deploy["environment"], "dev")
        self.assertEqual(deploy["concurrency"]["cancel-in-progress"], "false")
        self.assertEqual(deploy["permissions"]["id-token"], "write")
        self.assertEqual(deploy["steps"][0]["with"]["ref"], "${{ github.sha }}")

    def test_merge_gate_and_stale_rerun(self):
        gate = self.jobs["verify"]["steps"][0]["with"]["script"]
        stale = next(
            step["with"]["script"]
            for step in self.jobs["deploy"]["steps"]
            if "github-script" in step.get("uses", "")
        )
        code = """
const assert = require('node:assert/strict')
const context = {sha:'merged', repo:{}}
const core = {notice(){}, setFailed(){throw new Error('stale')}}
let pulls = []
let head = context.sha
const github = {
  paginate: async () => pulls,
  rest:{repos:{},git:{getRef:async()=>({data:{object:{sha:head}}})}}
}
const gate = async () => {GATE}
const stale = async () => {STALE}
;(async () => {
  process.env.GITHUB_REPOSITORY = 'test/repo'
  assert.equal(await gate(), false)
  const pr = {merged_at:'today',merge_commit_sha:'merged',base:{ref:'main',repo:{full_name:'test/repo'}}}
  pulls = [pr]
  assert.equal(await gate(), true)
  for (const change of [{merged_at:null},{merge_commit_sha:'old'},{base:{ref:'demo'}}]) {
    pulls = [{...pr,...change}]
    assert.equal(await gate(), false)
  }
  await stale()
  head = 'new'
  await assert.rejects(stale, /stale/)
})()
""".replace("GATE", gate).replace("STALE", stale)
        subprocess.run(["node", "-e", code], check=True)

    def test_unattended_deployment(self):
        with (
            patch.dict(
                "os.environ", {"BUDGET_EMAIL": "example@example.com"}, clear=True
            ),
            patch("sys.argv", ["platform.py", "deploy", "dev", "--non-interactive"]),
            patch.object(platform.subprocess, "run") as run,
        ):
            platform.main()
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[2:4], ["deploy", "fish-market-dev"])
            self.assertEqual(cmd[cmd.index("--require-approval") + 1], "never")
            self.assertIn("region=eu-west-2", cmd)
