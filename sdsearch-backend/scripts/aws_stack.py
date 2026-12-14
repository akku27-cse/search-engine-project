"""Shared deployment entry point for the Bash and PowerShell launchers."""

import argparse
import json
import os
import re
import shutil
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
INFRA = ROOT / "infrastructure"
OWNER = {"Key": "Application", "Value": "SDSearch"}


def run(*args, capture=False, input_text=None):
    executable = shutil.which(args[0])
    if not executable:
        raise SystemExit(f"Install {args[0]} and add it to PATH.")
    return subprocess.run(
        [executable, *args[1:]],
        cwd=ROOT,
        check=True,
        text=True,
        input=input_text,
        stdout=subprocess.PIPE if capture else None,
    ).stdout


def managed_stack(cf, name):
    try:
        stack = cf.describe_stacks(StackName=name)["Stacks"][0]
    except cf.exceptions.ClientError as exc:
        if exc.response["Error"]["Code"] == "ValidationError" and "does not exist" in str(exc):
            return None
        raise
    if OWNER not in stack.get("Tags", []):
        raise SystemExit("The named stack does not have the SDSearch ownership tag.")
    return stack


def ensure_repository(ecr, name):
    try:
        repository = ecr.describe_repositories(repositoryNames=[name])["repositories"][0]
        tags = ecr.list_tags_for_resource(resourceArn=repository["repositoryArn"])["tags"]
        if OWNER not in tags:
            raise SystemExit("Choose a dedicated SDSearch repository tagged Application=SDSearch.")
    except ecr.exceptions.RepositoryNotFoundException:
        repository = ecr.create_repository(
            repositoryName=name, imageTagMutability="IMMUTABLE", tags=[OWNER]
        )["repository"]
    ecr.put_lifecycle_policy(
        repositoryName=name, lifecyclePolicyText=(INFRA / "ecr-lifecycle.json").read_text()
    )
    return repository["repositoryUri"]


def retire_previous(session, ecr, repository, uri, digest):
    """Retire only a dedicated release once no regional Lambda version references its digest."""
    image_uri = uri + "@" + digest
    lambdas = session.client("lambda")
    for page in lambdas.get_paginator("list_functions").paginate(FunctionVersion="ALL"):
        for function in page["Functions"]:
            if function.get("PackageType") == "Image":
                code = lambdas.get_function(FunctionName=function["FunctionArn"])["Code"]
                if code.get("ResolvedImageUri") == image_uri:
                    return
    image = ecr.batch_get_image(repositoryName=repository, imageIds=[{"imageDigest": digest}])[
        "images"
    ]
    if image:
        ecr.put_image(
            repositoryName=repository,
            imageTag="retired-" + digest.split(":")[1],
            imageManifest=image[0]["imageManifest"],
        )


def deploy(args, session, account):
    for tool in ("docker", "sam"):
        run(tool, "--version")
    run("docker", "info", "--format", "{{.OSType}}", capture=True)
    cf = session.client("cloudformation")
    previous = managed_stack(cf, args.stack)
    previous_uri = next(
        (
            p["ParameterValue"]
            for p in (previous or {}).get("Parameters", [])
            if p["ParameterKey"] == "ImageUri"
        ),
        None,
    )
    ecr = session.client("ecr")
    uri = ensure_repository(ecr, args.repository)
    registry = uri.split("/")[0]
    if not registry.startswith(account + "."):
        raise SystemExit("Registry ownership mismatch.")
    credential = run("aws", "ecr", "get-login-password", "--region", args.region, capture=True)
    run("docker", "login", "--username", "AWS", "--password-stdin", registry, input_text=credential)
    tag = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:12]
    image = uri + ":" + tag
    run(
        "docker",
        "buildx",
        "build",
        "--platform",
        "linux/amd64",
        "--provenance=false",
        "--load",
        "--label",
        "org.opencontainers.image.version=" + tag,
        "--tag",
        image,
        ".",
    )
    run("docker", "push", image)
    digest = ecr.describe_images(repositoryName=args.repository, imageIds=[{"imageTag": tag}])[
        "imageDetails"
    ][0]["imageDigest"]
    image_uri = uri + "@" + digest
    deploy_args = [
        "sam",
        "deploy",
        "--template-file",
        str(INFRA / "template.yaml"),
        "--stack-name",
        args.stack,
        "--region",
        args.region,
        "--capabilities",
        "CAPABILITY_IAM",
        "--image-repository",
        uri,
        "--no-fail-on-empty-changeset",
        "--tags",
        "Application=SDSearch",
        "--parameter-overrides",
        "ImageUri=" + image_uri,
    ]
    for value in args.parameter:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*=.+", value) or value.startswith("ImageUri="):
            raise SystemExit("Use --parameter Name=Value for SAM parameters other than ImageUri.")
        deploy_args.append(value)
    if args.redis:
        deploy_args.append("RedisEnabled=" + ("true" if args.redis == "enabled" else "false"))
    run(*deploy_args)
    stack = managed_stack(cf, args.stack)
    print(next(o["OutputValue"] for o in stack["Outputs"] if o["OutputKey"] == "ApiBaseUrl"))
    if (
        args.retire_previous
        and previous_uri
        and previous_uri.startswith(uri + "@sha256:")
        and previous_uri != image_uri
    ):
        retire_previous(session, ecr, args.repository, uri, previous_uri.split("@")[1])


def destroy(args, session, account):
    cf = session.client("cloudformation")
    stack = managed_stack(cf, args.stack)
    if not stack:
        print("The selected stack is absent.")
        return
    print(
        f"Delete stack {args.stack} in account {account}, region {args.region}, including its log groups."
    )
    if input("Type the exact stack name to confirm: ") != args.stack:
        raise SystemExit("Deletion cancelled.")
    cf.delete_stack(StackName=stack["StackId"])
    cf.get_waiter("stack_delete_complete").wait(StackName=stack["StackId"])
    print("Stack deleted. ECR images, SSM parameters and external MongoDB data are retained.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["deploy", "destroy"])
    parser.add_argument("--stack", default=os.getenv("SDSEARCH_STACK", "sdsearch"))
    parser.add_argument("--region", default=os.getenv("AWS_REGION", "ap-south-1"))
    parser.add_argument("--repository", default=os.getenv("AWS_ECR_REPOSITORY", "sdsearch-backend"))
    parser.add_argument("--parameter", action="append", default=[])
    parser.add_argument(
        "--redis",
        choices=["enabled", "disabled"],
        help="Enable or disable Upstash for both functions",
    )
    parser.add_argument(
        "--retire-previous",
        action="store_true",
        help="Mark the replaced release eligible for lifecycle expiry in a dedicated repository",
    )
    args = parser.parse_args()
    if args.redis and any(p.startswith("RedisEnabled=") for p in args.parameter):
        parser.error("Choose one RedisEnabled setting")
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9-]{0,54}", args.stack):
        parser.error("Stack name must fit the generated Lambda function names")
    identity = run(
        "aws",
        "sts",
        "get-caller-identity",
        "--region",
        args.region,
        "--output",
        "json",
        capture=True,
    )
    account = json.loads(identity)["Account"]
    session = boto3.Session(region_name=args.region)
    if session.client("sts").get_caller_identity()["Account"] != account:
        raise SystemExit("AWS CLI and SDK accounts differ.")
    (deploy if args.action == "deploy" else destroy)(args, session, account)


if __name__ == "__main__":
    main()
