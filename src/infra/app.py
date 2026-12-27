"""Synthesize an isolated fish market platform. Run from the repository root."""

import os

from aws_cdk import App, Environment, Tags

from src.infra.target import stack_name
from src.infra.market import MarketStack


def main():
    app = App()
    prefix = app.node.get_context("prefix")
    stage = app.node.get_context("environment")
    region = app.node.get_context("region")
    name = stack_name(prefix, stage, region)
    disposable = app.node.try_get_context("disposable") == "true"
    if disposable and (prefix, stage) != ("fish-market", "teardown"):
        raise ValueError("Disposable mode is reserved for fish-market-teardown")
    stack = MarketStack(
        app,
        name,
        disposable=disposable,
        env=Environment(account=os.getenv("CDK_DEFAULT_ACCOUNT"), region=region),
    )
    Tags.of(stack).add("Environment", stage)
    Tags.of(stack).add("Project", prefix)
    app.synth()


if __name__ == "__main__":
    main()
