"""Environment storage and resource policies protecting each pipeline prefix."""

from aws_cdk import CfnOutput, RemovalPolicy, Stack, aws_iam as iam, aws_s3 as s3

# Role keys are shared by the grant and deny rules.
WRITERS = {
    "bronze/files": "FileLoader",
    "bronze/api": "ApiLoader",
    "silver/prices": "SilverPrices",
    "silver/sales/workflow": "SilverJob",
    "gold/workflow": "GoldJob",
}


class Lake:
    def __init__(self, stack: Stack, *, disposable=False):
        self.bucket = s3.Bucket(
            stack,
            "Lake",
            versioned=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            object_ownership=s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
            removal_policy=RemovalPolicy.DESTROY
            if disposable
            else RemovalPolicy.RETAIN,
        )
        CfnOutput(stack, "LakeBucket", value=self.bucket.bucket_name)
        for layer in ("bronze", "silver", "gold"):
            CfnOutput(
                stack,
                layer.title() + "Location",
                value=self.bucket.s3_url_for_object(layer + "/"),
            )

    def protect(self, roles):
        for layer in ("bronze", "silver", "gold"):
            writers = [
                roles[key].role_arn
                for path, key in WRITERS.items()
                if path.startswith(layer + "/")
            ]
            self.bucket.add_to_resource_policy(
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
                    resources=[self.bucket.arn_for_objects(layer + "/*")],
                    conditions={"ArnNotEquals": {"aws:PrincipalArn": writers}},
                )
            )


class PipelineAccess:
    """Create a service identity per task and scope every lake grant."""

    def __init__(self, stack, bucket):
        self.stack = stack
        self.lake = bucket
        self.roles = {}

    def role(self, key, service):
        role = iam.Role(
            self.stack,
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
        if "s3:PutObject" in actions:
            for path in paths:
                if path.startswith("_metadata/"):
                    continue
                if not any(
                    key == writer and path.startswith(prefix + "/")
                    for prefix, writer in WRITERS.items()
                ):
                    raise ValueError(f"{key} cannot write {path}")
        self.allow(key, actions, [self.lake.arn_for_objects(p) for p in paths])

    def listing(self, key, *prefixes):
        self.allow(
            key,
            ["s3:ListBucket"],
            [self.lake.bucket_arn],
            {"StringLike": {"s3:prefix": list(prefixes)}},
        )
