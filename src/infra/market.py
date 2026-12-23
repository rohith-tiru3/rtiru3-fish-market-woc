"""Storage, ingestion, pricing, orchestration and spend alerts for one environment."""

from pathlib import Path

from aws_cdk import (
    ArnFormat,
    CfnOutput,
    CfnParameter,
    Duration,
    RemovalPolicy,
    Stack,
    aws_apigatewayv2 as api,
    aws_athena as athena,
    aws_budgets as budgets,
    aws_glue as glue,
    aws_iam as iam,
    aws_lambda as fn,
    aws_logs as logs,
    aws_s3 as s3,
)

from src.infra.workflow import pipeline

ROOT = Path(__file__).resolve().parents[2]


class MarketStack(Stack):
    def __init__(self, scope, name, **kwargs):
        super().__init__(scope, name, **kwargs)
        self.budget()
        self.lake = s3.Bucket(
            self,
            "Lake",
            versioned=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            object_ownership=s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.roles = {}
        self.build_dir = ROOT / ".cdk-build"
        pointer = self.build_dir / "dependencies"
        if not pointer.exists():
            raise ValueError(
                "Run bash scripts/setup_cdk.sh to prepare Lambda dependencies"
            )
        deps = ROOT / pointer.read_text().strip()
        layer = fn.LayerVersion(
            self,
            "Dependencies",
            code=fn.Code.from_asset(str(deps)),
            compatible_runtimes=[fn.Runtime.PYTHON_3_13],
        )
        ingestion = fn.Code.from_asset(
            str(ROOT / "src/ingestion"), exclude=["__pycache__", "*.pyc", ".gitkeep"]
        )
        files = self.function(
            "FileLoader", "files", "aws_bronze.files_handler", ingestion, layer
        )
        loader, mock, gateway = self.api(ingestion, layer)
        self.loader_access("FileLoader", "files")
        self.loader_access("ApiLoader", "api")
        prices = self.pricing()
        workflow = pipeline(self, files, loader)
        self.guard_layers()
        for key, value in {
            "LakeBucket": self.lake.bucket_name,
            "FileFunction": files.function_name,
            "ApiFunction": loader.function_name,
            "MockFunction": mock.function_name,
            "MockApiUrl": gateway.attr_api_endpoint,
            "PricesFunction": prices.function_name,
            "PipelineWorkflow": workflow.ref,
        }.items():
            CfnOutput(self, key, value=value)

    def budget(self):
        email = CfnParameter(
            self,
            "BudgetEmail",
            type="String",
            no_echo=True,
            allowed_pattern=r"[^@\s]+@[^@\s]+\.[^@\s]+",
            description="AWS Budgets email recipient",
        )
        amount = CfnParameter(self, "BudgetUSD", type="Number", default=30, min_value=1)
        budget = budgets.CfnBudget
        notices = [
            budget.NotificationWithSubscribersProperty(
                notification=budget.NotificationProperty(
                    notification_type="ACTUAL",
                    comparison_operator="GREATER_THAN",
                    threshold=threshold,
                    threshold_type="PERCENTAGE",
                ),
                subscribers=[
                    budget.SubscriberProperty(
                        subscription_type="EMAIL", address=email.value_as_string
                    )
                ],
            )
            for threshold in (50, 90)
        ]
        budget(
            self,
            "MonthlyBudget",
            budget=budget.BudgetDataProperty(
                budget_name=f"{self.stack_name}-monthly",
                budget_type="COST",
                time_unit="MONTHLY",
                budget_limit=budget.SpendProperty(
                    amount=amount.value_as_number, unit="USD"
                ),
            ),
            notifications_with_subscribers=notices,
        )

    def role(self, key, service):
        role = iam.Role(
            self,
            key + "Role",
            assumed_by=iam.ServicePrincipal(service + ".amazonaws.com"),
        )
        self.roles[key] = role
        return role

    def allow(self, key, actions, resources, conditions=None):
        self.roles[key].add_to_policy(
            iam.PolicyStatement(
                actions=actions, resources=resources, conditions=conditions
            )
        )

    def objects(self, key, actions, *paths):
        self.allow(key, actions, [self.lake.arn_for_objects(p) for p in paths])

    def listing(self, key, *prefixes):
        self.allow(
            key,
            ["s3:ListBucket"],
            [self.lake.bucket_arn],
            {"StringLike": {"s3:prefix": list(prefixes)}},
        )

    def function(self, key, suffix, handler, code, layer=None, variables=None):
        name = f"{self.stack_name}-{suffix}"
        role = self.role(key, "lambda")
        log = logs.LogGroup(
            self,
            key + "Logs",
            log_group_name="/aws/lambda/" + name,
            retention=logs.RetentionDays.TWO_WEEKS,
            removal_policy=RemovalPolicy.DESTROY,
        )
        self.allow(
            key, ["logs:CreateLogStream", "logs:PutLogEvents"], [log.log_group_arn]
        )
        return fn.Function(
            self,
            key,
            function_name=name,
            runtime=fn.Runtime.PYTHON_3_13,
            handler=handler,
            code=code,
            role=role,
            log_group=log,
            layers=[layer] if layer else [],
            environment={"LAKE_BUCKET": self.lake.bucket_name, **(variables or {})},
            reserved_concurrent_executions=1,
            memory_size=512,
            timeout=Duration.seconds(20 if key == "MockApi" else 300),
        )

    def loader_access(self, key, source):
        manifest = f"_metadata/manifests/{source}/"
        paths = [manifest + "*", f"bronze/{source}/*"]
        prefixes = [manifest]
        if source == "api":
            watermark = "_metadata/watermarks/reviews.json"
            paths.append(watermark)
            prefixes.append(watermark)
        else:
            self.objects(
                key,
                ["s3:GetObject"],
                "incoming/raw/fish_market_sales.csv",
                "incoming/reference/stores.csv",
                "incoming/reference/fish_catalogue.json",
                "incoming/reference/price_list.json",
            )
        self.listing(key, *prefixes)
        self.objects(key, ["s3:GetObject", "s3:PutObject"], *paths)
        self.objects(key, ["s3:PutObject"], f"_metadata/run_reports/{source}/*")

    def api(self, code, layer):
        gateway = api.CfnApi(
            self, "MockGateway", name=self.stack_name + "-mock", protocol_type="HTTP"
        )
        loader = self.function(
            "ApiLoader",
            "api",
            "aws_bronze.api_handler",
            code,
            layer,
            {"GATEWAY_URL": gateway.attr_api_endpoint},
        )
        arn = self.format_arn(
            service="execute-api",
            resource=gateway.ref,
            resource_name="$default/GET",
            arn_format=ArnFormat.SLASH_RESOURCE_NAME,
        )
        self.allow(
            "ApiLoader",
            ["execute-api:Invoke"],
            [arn + "/" + route for route in ("fish", "prices", "reviews")],
        )
        rate = CfnParameter(
            self,
            "MockFailureRate",
            type="Number",
            default=0.05,
            min_value=0,
            max_value=1,
        )
        mock = self.function(
            "MockApi",
            "mock",
            "mock_gateway.handler",
            code,
            layer,
            {
                "FAILURE_RATE": rate.value_as_string,
                "LOADER_ARN_PREFIX": f"arn:{self.partition}:sts::{self.account}:assumed-role/{self.roles['ApiLoader'].role_name}/",
            },
        )
        self.objects(
            "MockApi",
            ["s3:GetObject"],
            "incoming/reference/fish_catalogue.json",
            "incoming/reference/price_list.json",
            "incoming/raw/customer_reviews.jsonl",
        )
        integration = api.CfnIntegration(
            self,
            "MockIntegration",
            api_id=gateway.ref,
            integration_type="AWS_PROXY",
            integration_uri=mock.function_arn,
            payload_format_version="2.0",
        )
        api.CfnRoute(
            self,
            "MockRoute",
            api_id=gateway.ref,
            route_key="GET /{endpoint}",
            authorization_type="AWS_IAM",
            target="integrations/" + integration.ref,
        )
        api.CfnStage(
            self,
            "MockStage",
            api_id=gateway.ref,
            stage_name="$default",
            auto_deploy=True,
            default_route_settings=api.CfnStage.RouteSettingsProperty(
                throttling_burst_limit=10, throttling_rate_limit=10
            ),
        )
        mock.add_permission(
            "Gateway",
            principal=iam.ServicePrincipal("apigateway.amazonaws.com"),
            source_arn=arn + "/*",
        )
        return loader, mock, gateway

    def pricing(self):
        database = self.stack_name.replace("-", "_") + "_silver"
        catalog = glue.CfnDatabase(
            self,
            "SilverDatabase",
            catalog_id=self.account,
            database_input=glue.CfnDatabase.DatabaseInputProperty(
                name=database, location_uri=self.lake.s3_url_for_object("silver/")
            ),
        )
        catalog.apply_removal_policy(RemovalPolicy.RETAIN)
        group = athena.CfnWorkGroup(
            self,
            "PricingQueries",
            name=self.stack_name + "-pricing",
            work_group_configuration=athena.CfnWorkGroup.WorkGroupConfigurationProperty(
                enforce_work_group_configuration=True,
                engine_version=athena.CfnWorkGroup.EngineVersionProperty(
                    selected_engine_version="Athena engine version 3"
                ),
                result_configuration=athena.CfnWorkGroup.ResultConfigurationProperty(
                    output_location=self.lake.s3_url_for_object(
                        "_metadata/athena/prices/"
                    )
                ),
            ),
        )
        key = "SilverPrices"
        code = fn.Code.from_asset(
            str(ROOT / "src/transformation"),
            exclude=["__pycache__", "*.sql", "gold.py", "silver_sales.py", ".gitkeep"],
        )
        prices = self.function(
            key,
            "silver-prices",
            "silver_prices.handler",
            code,
            variables={"PRICES_DATABASE": catalog.ref, "PRICES_WORKGROUP": group.ref},
        )
        self.listing(
            key,
            "_metadata/manifests/files/",
            "silver/prices*",
            "_metadata/athena/prices*",
        )
        self.objects(
            key,
            ["s3:GetObject"],
            "bronze/files/price_list/*",
            "_metadata/manifests/files/*",
        )
        self.objects(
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
        self.allow(
            key,
            ["s3:GetBucketLocation", "s3:ListBucketMultipartUploads"],
            [self.lake.bucket_arn],
        )
        self.allow(
            key,
            [
                "athena:StartQueryExecution",
                "athena:GetQueryExecution",
                "athena:GetQueryResults",
                "athena:GetWorkGroup",
            ],
            [self.format_arn(service="athena", resource="workgroup/" + group.ref)],
        )
        self.allow(
            key,
            [
                "glue:GetDatabase",
                "glue:GetTable",
                "glue:CreateTable",
                "glue:UpdateTable",
            ],
            [
                self.format_arn(service="glue", resource=r)
                for r in (
                    "catalog",
                    "database/" + database,
                    "table/" + database + "/prices",
                )
            ],
        )
        CfnOutput(self, "PricesDatabase", value=catalog.ref)
        CfnOutput(self, "PricesWorkgroup", value=group.ref)
        return prices

    def guard_layers(self):
        for layer, keys in {
            "bronze": ["FileLoader", "ApiLoader"],
            "silver": ["SilverPrices", "SilverJob"],
            "gold": ["GoldJob"],
        }.items():
            self.lake.add_to_resource_policy(
                iam.PolicyStatement(
                    sid="Only" + layer.title() + "PipelineWrites",
                    effect=iam.Effect.DENY,
                    principals=[iam.AnyPrincipal()],
                    actions=[
                        "s3:PutObject*",
                        "s3:DeleteObject*",
                        "s3:AbortMultipartUpload",
                        "s3:RestoreObject",
                    ],
                    resources=[self.lake.arn_for_objects(layer + "/*")],
                    conditions={
                        "ArnNotEquals": {
                            "aws:PrincipalArn": [
                                self.roles[key].role_arn for key in keys
                            ]
                        }
                    },
                )
            )
            CfnOutput(
                self,
                layer.title() + "Location",
                value=self.lake.s3_url_for_object(layer + "/"),
            )
