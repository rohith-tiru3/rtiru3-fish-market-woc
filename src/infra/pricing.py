"""Glue catalogue and Athena workgroup for the Iceberg price pipeline."""

from aws_cdk import (
    CfnOutput,
    RemovalPolicy,
    aws_athena as athena,
    aws_glue as glue,
    aws_lambda as fn,
)
from src.infra.compute import ROOT


def pricing(stack, functions, access, *, disposable=False):
    lake = access.lake
    database = stack.stack_name.replace("-", "_") + "_silver"
    catalog = glue.CfnDatabase(
        stack,
        "SilverDatabase",
        catalog_id=stack.account,
        database_input=glue.CfnDatabase.DatabaseInputProperty(
            name=database, location_uri=lake.s3_url_for_object("silver/")
        ),
    )
    catalog.apply_removal_policy(
        RemovalPolicy.DESTROY if disposable else RemovalPolicy.RETAIN
    )
    group = athena.CfnWorkGroup(
        stack,
        "PricingQueries",
        name=stack.stack_name + "-pricing",
        work_group_configuration=athena.CfnWorkGroup.WorkGroupConfigurationProperty(
            enforce_work_group_configuration=True,
            engine_version=athena.CfnWorkGroup.EngineVersionProperty(
                selected_engine_version="Athena engine version 3"
            ),
            result_configuration=athena.CfnWorkGroup.ResultConfigurationProperty(
                output_location=lake.s3_url_for_object("_metadata/athena/prices/")
            ),
        ),
    )
    key = "SilverPrices"
    code = fn.Code.from_asset(
        str(ROOT / "src/transformation"),
        exclude=["__pycache__", "*.sql", "gold.py", "silver_sales.py", ".gitkeep"],
    )
    prices = functions.function(
        key,
        "silver-prices",
        "silver_prices.handler",
        code,
        variables={"PRICES_DATABASE": catalog.ref, "PRICES_WORKGROUP": group.ref},
    )
    access.listing(
        key,
        "_metadata/manifests/files/",
        "silver/prices",
        "silver/prices/*",
        "_metadata/athena/prices",
        "_metadata/athena/prices/*",
    )
    access.objects(
        key,
        ["s3:GetObject"],
        "bronze/files/price_list/*",
        "_metadata/manifests/files/*",
    )
    access.objects(
        key,
        [
            "s3:GetObject",
            "s3:PutObject",
            "s3:AbortMultipartUpload",
            "s3:ListMultipartUploadParts",
        ],
        "silver/prices/*",
        "_metadata/athena/prices/*",
    )
    access.allow(
        key,
        ["s3:GetBucketLocation", "s3:ListBucketMultipartUploads"],
        [lake.bucket_arn],
    )
    access.allow(
        key,
        [
            "athena:StartQueryExecution",
            "athena:GetQueryExecution",
            "athena:GetQueryResults",
            "athena:GetWorkGroup",
        ],
        [stack.format_arn(service="athena", resource="workgroup/" + group.ref)],
    )
    access.allow(
        key,
        [
            "glue:GetDatabase",
            "glue:GetTable",
            "glue:CreateTable",
            "glue:UpdateTable",
        ],
        [
            stack.format_arn(service="glue", resource=r)
            for r in (
                "catalog",
                "database/" + database,
                "table/" + database + "/prices",
            )
        ],
    )
    CfnOutput(stack, "PricesDatabase", value=catalog.ref)
    CfnOutput(stack, "PricesWorkgroup", value=group.ref)
    return prices
