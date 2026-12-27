"""Compare synthesized resources at the PR base and merge, without AWS access."""

import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path


def changes(before, after):
    counts = Counter()
    for key in sorted(before.keys() | after.keys()):
        if key not in before:
            counts["add"] += 1
        elif key not in after:
            counts["remove"] += 1
        elif before[key] != after[key]:
            counts["modify"] += 1
    return {k: counts[k] for k in ("add", "modify", "remove")}


def synth(repo, out, stage):
    subprocess.run(
        [
            "bash",
            "scripts/cdk.sh",
            "synth",
            "--quiet",
            "--no-lookups",
            "-c",
            f"environment={stage}",
            "--output",
            str(out),
        ],
        cwd=repo,
        check=True,
    )
    (template,) = out.glob("*.template.json")
    return json.loads(template.read_text())["Resources"]


def main(base):
    root = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        original = folder / "base"
        subprocess.run(
            ["git", "worktree", "add", "--detach", str(original), base], check=True
        )
        try:
            has_base = (original / "cdk.json").is_file()
            if has_base:
                subprocess.run(
                    ["bash", "scripts/setup_cdk.sh"], cwd=original, check=True
                )
            plan = {}
            for stage in ("dev", "demo"):
                before = (
                    synth(original, folder / ("base-" + stage), stage)
                    if has_base
                    else {}
                )
                after = synth(root, folder / ("merged-" + stage), stage)
                plan[stage] = changes(before, after)
        finally:
            subprocess.run(
                ["git", "worktree", "remove", "--force", str(original)], check=True
            )
    print(json.dumps(plan, indent=2))
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            print("plan=" + json.dumps(plan), file=output)
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            print("### CDK resource changes against PR base\n", file=summary)
            print(
                "Offline template comparison. No live AWS diff or deployment.\n",
                file=summary,
            )
            for stage, counts in plan.items():
                print(
                    f"- {stage} — {counts['add']} added, {counts['modify']} modified, {counts['remove']} removed",
                    file=summary,
                )


if __name__ == "__main__":
    main(sys.argv[1])
