"""Glue workflow and data access for each job."""

from aws_cdk import aws_glue as glue, aws_s3_assets as assets

from scripts.package_glue import ROOT, package

SILVER = "silver/sales/workflow/*"
GOLD = "gold/workflow/*"
META = "_metadata/workflow/*/"
DUCKDB = "duckdb==1.4.3"
TRANSFORM = DUCKDB + ",numpy==1.26.4,pyarrow==17.0.0"


def pipeline(stack, access, files, api):
    script_path = ROOT / ".cdk-build/glue_job.py"
    script_path.write_text(package())
    script = assets.Asset(stack, "GlueScript", path=str(script_path))
    workflow = glue.CfnWorkflow(
        stack,
        "MarketWorkflow",
        name=stack.stack_name + "-pipeline",
        max_concurrent_runs=1,
    )
    jobs = {}

    def job(key, stage, *, loader=None, modules=None, reads=(), writes=()):
        role = access.role(key, "glue")
        access.allow(
            key, ["s3:GetObject"], [script.bucket.arn_for_objects(script.s3_object_key)]
        )
        access.allow(
            key,
            ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
            [
                stack.format_arn(
                    service="logs", resource="log-group:/aws-glue/python-jobs/*"
                )
            ],
        )
        args = {"--bucket": access.lake.bucket_name, "--stage": stage}
        if loader:
            args["--function"] = loader.function_name
            access.allow(key, ["lambda:InvokeFunction"], [loader.function_arn])
        if stage == "ingest_api":
            args.update({"--workflow": workflow.ref, "--retry_delay": "15"})
            access.allow(
                key,
                ["glue:GetWorkflowRunProperties", "glue:PutWorkflowRunProperties"],
                [stack.format_arn(service="glue", resource="workflow/" + workflow.ref)],
            )
        if modules:
            args["--additional-python-modules"] = modules
        if reads:
            access.objects(key, ["s3:GetObject"], *reads)
        if stage != "publish_report":
            writes = (*writes, META + stage + ".json")
        access.objects(key, ["s3:PutObject"], *writes)
        task = glue.CfnJob(
            stack,
            key,
            role=role.role_arn,
            name=stack.stack_name + "-" + stage,
            command=glue.CfnJob.JobCommandProperty(
                name="pythonshell",
                python_version="3.9",
                script_location=script.s3_object_url,
            ),
            default_arguments=args,
            max_capacity=1 if modules else 0.0625,
            max_retries=2 if stage == "ingest_api" else 0,
            timeout=15,
        )
        jobs[stage] = task.ref

    job("FilesJob", "ingest_files", loader=files)
    job("ApiJob", "ingest_api", loader=api)
    job(
        "SilverJob",
        "bronze_to_silver",
        modules=TRANSFORM,
        reads=("_metadata/manifests/*", "bronze/files/*", "bronze/api/reviews/*"),
        writes=(SILVER,),
    )
    access.listing("SilverJob", "_metadata/manifests/")
    job("GoldJob", "silver_to_gold", modules=TRANSFORM, reads=(SILVER,), writes=(GOLD,))
    job(
        "TestsJob",
        "run_tests",
        modules=DUCKDB,
        reads=(GOLD, META + "bronze_to_silver.json", META + "silver_to_gold.json"),
    )
    job(
        "ReportJob",
        "publish_report",
        reads=tuple(META + name + ".json" for name in jobs),
        writes=("_metadata/run_reports/workflow/*",),
    )

    trigger = glue.CfnTrigger
    parents = ["ingest_files", "ingest_api"]
    previous = trigger(
        stack,
        "StartPipeline",
        workflow_name=workflow.ref,
        type="ON_DEMAND",
        actions=[trigger.ActionProperty(job_name=jobs[n]) for n in parents],
    )
    for stage in ("bronze_to_silver", "silver_to_gold", "run_tests", "publish_report"):
        conditions = [
            trigger.ConditionProperty(
                job_name=jobs[n], logical_operator="EQUALS", state="SUCCEEDED"
            )
            for n in parents
        ]
        current = trigger(
            stack,
            "Start" + stage.title().replace("_", ""),
            workflow_name=workflow.ref,
            type="CONDITIONAL",
            start_on_creation=True,
            predicate=trigger.PredicateProperty(logical="AND", conditions=conditions),
            actions=[trigger.ActionProperty(job_name=jobs[stage])],
        )
        current.add_resource_dependency(previous)
        previous = current
        parents = [stage]
    return workflow
