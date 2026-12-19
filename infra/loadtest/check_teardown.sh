#!/usr/bin/env bash
set -euo pipefail

export AWS_REGION=eu-central-1 AWS_DEFAULT_REGION=eu-central-1 AWS_PAGER=""
exec python - <<'PY'
import json
import os
import shutil
import subprocess
import sys
import time

STAND = "eb-loadtest"
REGION = os.environ["AWS_REGION"]


def aws(*args, missing=()):
    result = subprocess.run([shutil.which("aws") or "aws", *args, "--output", "json"], capture_output=True, text=True)
    if result.returncode:
        if any(f"({code})" in result.stderr for code in missing):
            return {}
        sys.exit(result.stderr.strip() or f"AWS CLI failed for {' '.join(args[:2])}")
    return json.loads(result.stdout or "{}")


def tagged(tags, key="Key", value="Value"):
    return any(tag[key] == "Stand" and tag[value] == STAND for tag in tags)


def remaining():
    identity = aws("sts", "get-caller-identity")
    account = identity["Account"]
    partition = identity["Arn"].split(":")[1]
    resources = {item["ResourceARN"] for item in
                 aws("resourcegroupstaggingapi", "get-resources", "--tag-filters", f"Key=Stand,Values={STAND}")
                 .get("ResourceTagMappingList", ())}

    for db in aws("rds", "describe-db-instances").get("DBInstances", ()):
        if db["DBInstanceIdentifier"].startswith(STAND):
            resources.add(db["DBInstanceArn"])
    for snapshot in aws("rds", "describe-db-snapshots").get("DBSnapshots", ()):
        if snapshot["DBSnapshotIdentifier"].startswith(STAND) or snapshot["DBInstanceIdentifier"].startswith(STAND):
            resources.add(snapshot["DBSnapshotArn"])

    for arn in aws("ecs", "list-clusters").get("clusterArns", ()):
        response = aws("ecs", "list-tags-for-resource", "--resource-arn", arn,
                       missing=("ClusterNotFoundException", "ResourceNotFoundException"))
        if tagged(response.get("tags", ()), "key", "value"):
            resources.add(arn)

    load_balancers = aws("elbv2", "describe-load-balancers").get("LoadBalancers", ())
    for lb in load_balancers:
        response = aws("elbv2", "describe-tags", "--resource-arns", lb["LoadBalancerArn"],
                       missing=("LoadBalancerNotFound",))
        resources.update(group["ResourceArn"] for group in response.get("TagDescriptions", ()) if tagged(group["Tags"]))

    for vpc in aws("ec2", "describe-vpcs", "--filters", f"Name=tag:Stand,Values={STAND}").get("Vpcs", ()):
        resources.add(f"arn:{partition}:ec2:{REGION}:{vpc.get('OwnerId', account)}:vpc/{vpc['VpcId']}")

    for repo in aws("ecr", "describe-repositories").get("repositories", ()):
        if repo["repositoryName"].startswith(STAND):
            resources.add(repo["repositoryArn"])
    for bucket in aws("s3api", "list-buckets").get("Buckets", ()):
        if bucket["Name"].startswith(STAND):
            resources.add(f"arn:{partition}:s3:::{bucket['Name']}")
    for group in aws("logs", "describe-log-groups", "--log-group-name-prefix", f"/{STAND}").get("logGroups", ()):
        resources.add(group["arn"].removesuffix(":*"))

    for group in aws("route53resolver", "list-firewall-rule-groups").get("FirewallRuleGroups", ()):
        if group["Name"].startswith(STAND):
            resources.add(group["Arn"])

    secret = aws("secretsmanager", "describe-secret", "--secret-id", f"{STAND}/db", missing=("ResourceNotFoundException",))
    if secret:
        resources.add(secret["ARN"])
    # Budgets uses the us-east-1 API endpoint for this account-wide service.
    budget = aws("budgets", "describe-budget", "--region", "us-east-1", "--account-id", account,
                 "--budget-name", STAND, missing=("NotFoundException",))
    if budget.get("Budget"):
        resources.add(f"arn:{partition}:budgets::{account}:budget/{STAND}")
    return resources


resources = remaining()
if resources:
    time.sleep(float(os.environ.get("CHECK_RETRY_SECONDS", "60")))
    resources = remaining()
if resources:
    print("\n".join(sorted(resources)))
    sys.exit(1)
PY
