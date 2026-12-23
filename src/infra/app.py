"""Synthesize an isolated fish market platform. Run from the repository root."""

import os
import re

from aws_cdk import App, Environment, Tags

from src.infra.market import MarketStack


def main():
    app = App()
    prefix = app.node.get_context("prefix") or "fish-market"
    stage = app.node.get_context("environment") or "dev"
    region = app.node.get_context("region") or "eu-west-2"
    for label in (prefix, stage):
        if not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", label):
            raise ValueError("Use lowercase letters, digits and single hyphens")
    name = f"{prefix}-{stage}"
    if len(name) > 40 or name == "fish-market-bronze":
        raise ValueError(
            "Use a new stack name of at most 40 characters, distinct from the live SAM stack"
        )
    stack = MarketStack(
        app,
        name,
        env=Environment(account=os.getenv("CDK_DEFAULT_ACCOUNT"), region=region),
    )
    Tags.of(stack).add("Environment", stage)
    Tags.of(stack).add("Project", prefix)
    app.synth()


if __name__ == "__main__":
    main()
