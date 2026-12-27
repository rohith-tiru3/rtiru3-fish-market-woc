"""Shared checks for CLI output paths and CDK stack names."""

import re


def stack_name(prefix, stage, region):
    if not region or not re.fullmatch(r"[a-z]{2}(?:-[a-z]+)+-[0-9]+", region):
        raise ValueError("Use an AWS region code such as eu-west-2")
    for label in (prefix, stage):
        if not label or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", label):
            raise ValueError("Use lowercase letters, digits and single hyphens")
    name = f"{prefix}-{stage}"
    if len(name) > 40 or name == "fish-market-bronze":
        raise ValueError(
            "Use a new stack name of at most 40 characters, distinct from the live SAM stack"
        )
    return name
