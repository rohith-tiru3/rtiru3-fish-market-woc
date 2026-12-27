"""Lambda assets, per-function execution roles and IAM-authenticated mock API."""

from pathlib import Path
from aws_cdk import (
    ArnFormat,
    CfnParameter,
    Duration,
    RemovalPolicy,
    aws_apigatewayv2 as api,
    aws_iam as iam,
    aws_lambda as fn,
    aws_logs as logs,
)
from src.ingestion.land_files import SOURCES

ROOT = Path(__file__).resolve().parents[2]


class Functions:
    def __init__(self, stack, access):
        self.stack = stack
        self.access = access
        self.lake = access.lake

    def ingestion(self):
        pointer = ROOT / ".cdk-build/dependencies"
        if not pointer.is_file():
            raise ValueError(
                "Run bash scripts/setup_cdk.sh to prepare Lambda dependencies"
            )
        deps = ROOT / pointer.read_text().strip()
        layer = fn.LayerVersion(
            self.stack,
            "Dependencies",
            code=fn.Code.from_asset(str(deps)),
            compatible_runtimes=[fn.Runtime.PYTHON_3_13],
        )
        code = fn.Code.from_asset(
            str(ROOT / "src/ingestion"), exclude=["__pycache__", "*.pyc", ".gitkeep"]
        )
        files = self.function(
            "FileLoader", "files", "aws_bronze.files_handler", code, layer
        )
        loader, mock, gateway = self.api(code, layer)
        self.loader_access("FileLoader", "files")
        self.loader_access("ApiLoader", "api")
        return files, loader, mock, gateway

    def function(self, key, suffix, handler, code, layer=None, variables=None):
        name = f"{self.stack.stack_name}-{suffix}"
        role = self.access.role(key, "lambda")
        log = logs.LogGroup(
            self.stack,
            key + "Logs",
            log_group_name="/aws/lambda/" + name,
            retention=logs.RetentionDays.TWO_WEEKS,
            removal_policy=RemovalPolicy.DESTROY,
        )
        self.access.allow(
            key, ["logs:CreateLogStream", "logs:PutLogEvents"], [log.log_group_arn]
        )
        return fn.Function(
            self.stack,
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
            prefixes.append(
                watermark
            )  # The loader lists this key before checkpoint repair.
        else:
            self.access.objects(
                key,
                ["s3:GetObject"],
                *("incoming/" + path for path in SOURCES),
            )
        self.access.listing(key, *prefixes)
        self.access.objects(key, ["s3:GetObject", "s3:PutObject"], *paths)
        self.access.objects(key, ["s3:PutObject"], f"_metadata/run_reports/{source}/*")

    def api(self, code, layer):
        gateway = api.CfnApi(
            self.stack,
            "MockGateway",
            name=self.stack.stack_name + "-mock",
            protocol_type="HTTP",
        )
        loader = self.function(
            "ApiLoader",
            "api",
            "aws_bronze.api_handler",
            code,
            layer,
            {"GATEWAY_URL": gateway.attr_api_endpoint},
        )
        arn = self.stack.format_arn(
            service="execute-api",
            resource=gateway.ref,
            resource_name="$default/GET",
            arn_format=ArnFormat.SLASH_RESOURCE_NAME,
        )
        self.access.allow(
            "ApiLoader",
            ["execute-api:Invoke"],
            [arn + "/" + route for route in ("fish", "prices", "reviews")],
        )
        rate = CfnParameter(
            self.stack,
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
                "LOADER_ARN_PREFIX": f"arn:{self.stack.partition}:sts::{self.stack.account}:assumed-role/{self.access.roles['ApiLoader'].role_name}/",
            },
        )
        self.access.objects(
            "MockApi",
            ["s3:GetObject"],
            "incoming/reference/fish_catalogue.json",
            "incoming/reference/price_list.json",
            "incoming/raw/customer_reviews.jsonl",
        )
        integration = api.CfnIntegration(
            self.stack,
            "MockIntegration",
            api_id=gateway.ref,
            integration_type="AWS_PROXY",
            integration_uri=mock.function_arn,
            payload_format_version="2.0",
        )
        api.CfnRoute(
            self.stack,
            "MockRoute",
            api_id=gateway.ref,
            route_key="GET /{endpoint}",
            authorization_type="AWS_IAM",
            target="integrations/" + integration.ref,
        )
        api.CfnStage(
            self.stack,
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
