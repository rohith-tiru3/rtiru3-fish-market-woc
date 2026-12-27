"""Compose one isolated CDK stack without importing resources from SAM."""

from aws_cdk import CfnOutput, Stack

from src.infra.budget import monthly_budget
from src.infra.compute import Functions
from src.infra.lake import Lake, PipelineAccess
from src.infra.pricing import pricing
from src.infra.workflow import pipeline


class MarketStack(Stack):
    def __init__(self, scope, name, *, disposable=False, **kwargs):
        super().__init__(scope, name, **kwargs)
        budget = monthly_budget(self)
        lake = Lake(self, disposable=disposable)
        lake.bucket.node.add_dependency(budget)
        access = PipelineAccess(self, lake.bucket)
        functions = Functions(self, access)
        files, loader, mock, gateway = functions.ingestion()
        prices = pricing(self, functions, access, disposable=disposable)
        workflow = pipeline(self, access, files, loader)
        lake.protect(access.roles)
        for key, value in {
            "FileFunction": files.function_name,
            "ApiFunction": loader.function_name,
            "MockFunction": mock.function_name,
            "MockApiUrl": gateway.attr_api_endpoint,
            "PricesFunction": prices.function_name,
            "PipelineWorkflow": workflow.ref,
        }.items():
            CfnOutput(self, key, value=value)
