"""Collect read-only CloudFormation evidence for the isolated London exercise."""

import argparse
import hashlib
import json
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

NAME = "fish-market-teardown"
REGION = "eu-west-2"
ASSEMBLY = Path("cdk.out/teardown")
PROOF = Path("output/teardown")


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def template():
    data = (ASSEMBLY / f"{NAME}.template.json").read_bytes()
    resources = json.loads(data)["Resources"]
    check(
        all(r.get("DeletionPolicy", "Delete") == "Delete" for r in resources.values()),
        "Retention detected",
    )
    return hashlib.sha256(data).hexdigest(), {
        k: v["Type"] for k, v in resources.items()
    }


def inspect_stack(cf, stack_id, status):
    stack = cf.describe_stacks(StackName=stack_id)["Stacks"][0]
    check(
        stack["StackName"] == NAME and stack["StackStatus"] == status,
        "Unexpected stack or status",
    )
    digest, expected = template()
    resources = {}
    for page in cf.get_paginator("list_stack_resources").paginate(
        StackName=stack["StackId"]
    ):
        for r in page["StackResourceSummaries"]:
            check(
                r["ResourceStatus"] == status,
                f"{r['LogicalResourceId']} {r['ResourceStatus']}",
            )
            resources[r["LogicalResourceId"]] = r["ResourceType"]
    check(resources == expected, "CloudFormation inventory differs from template")
    return {
        "stack_id": stack["StackId"],
        "status": status,
        "time": stack.get("DeletionTime", stack["CreationTime"]).isoformat(),
        "template_sha256": digest,
        "resources": resources,
    }, {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["before", "deleted", "recreated"])
    parser.add_argument("--profile", default="rtiru-solirius")
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name=REGION)
    cf = session.client("cloudformation")
    s3 = session.client("s3")
    PROOF.mkdir(parents=True, exist_ok=True)
    if args.phase == "deleted":
        before = json.loads((PROOF / "before.json").read_text())
        proof, _ = inspect_stack(cf, before["stack_id"], "DELETE_COMPLETE")
        try:
            s3.head_bucket(Bucket=before["bucket"])
        except ClientError as exc:
            check(
                exc.response["ResponseMetadata"]["HTTPStatusCode"] == 404,
                "Bucket removal unconfirmed",
            )
        else:
            raise RuntimeError("Original lake still exists")
        proof["bucket_absent"] = True
    else:
        proof, outputs = inspect_stack(cf, NAME, "CREATE_COMPLETE")
        bucket = outputs["LakeBucket"]
        objects = s3.list_object_versions(Bucket=bucket, MaxKeys=1)
        check(
            not objects.get("Versions") and not objects.get("DeleteMarkers"),
            "Lake contains data",
        )
        proof["bucket"] = bucket
        if args.phase == "recreated":
            deleted = json.loads((PROOF / "deleted.json").read_text())
            before = json.loads((PROOF / "before.json").read_text())
            check(
                deleted["stack_id"] == before["stack_id"] != proof["stack_id"],
                "Expected new stack ID",
            )
            check(before["bucket"] != bucket, "Expected new lake")
            check(
                before["template_sha256"] == proof["template_sha256"],
                "Template changed",
            )
    (PROOF / (args.phase + ".json")).write_text(
        json.dumps(proof, indent=2, sort_keys=True) + "\n"
    )
    print(
        args.phase,
        proof["status"],
        len(proof["resources"]),
        "resources",
        proof["stack_id"].split("/")[-1],
    )


if __name__ == "__main__":
    main()
