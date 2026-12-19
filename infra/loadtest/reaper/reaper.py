"""Stop the load-test stand and remove retained data on the final schedule."""

import json
import os
import time
from itertools import batched


STAND = "eb-loadtest"
MISSING = {
    "ClusterNotFoundException", "ServiceNotFoundException", "ServiceNotActiveException", "TaskNotFoundException",
    "LoadBalancerNotFound", "InvalidVpcEndpointId.NotFound", "DBInstanceNotFound",
    "DBInstanceNotFoundFault", "DBSnapshotNotFound", "DBSnapshotNotFoundFault",
    "ResourceNotFoundException", "NoSuchBucket", "RepositoryNotFoundException",
    "NotFoundException", "NoSuchKey", "NoSuchVersion",
}
DB_INVALID_STATE = {"InvalidDBInstanceState", "InvalidDBInstanceStateFault"}


def error_code(error):
    return getattr(error, "response", {}).get("Error", {}).get("Code")


def call(operation, **params):
    try:
        return operation(**params)
    except Exception as error:
        if error_code(error) not in MISSING:
            raise
        return None


def pages(operation, items, cursor=None, **params):
    if cursor is None:
        cursor = {"nextToken": "nextToken"}
    while result := call(operation, **params):
        yield from result.get(items, ())
        continuation = {argument: result[key] for key, argument in cursor.items() if key in result}
        if not any(continuation.values()):
            break
        params.update(continuation)


def is_stand(tags):
    return any(tag.get("Key") == "Stand" and tag.get("Value") == STAND for tag in tags)


def scale_down(scaling, cluster, service):
    target = f"service/{cluster.rsplit('/', 1)[-1]}/{service}"
    params = {"ServiceNamespace": "ecs", "ScalableDimension": "ecs:service:DesiredCount"}
    response = call(scaling.describe_scalable_targets, ResourceIds=[target], **params) or {}
    if response.get("ScalableTargets"):
        call(scaling.register_scalable_target, ResourceId=target, MinCapacity=0, MaxCapacity=0, **params)


def stop_tasks(ecs, cluster):
    tasks = list(pages(ecs.list_tasks, "taskArns", cluster=cluster, desiredStatus="RUNNING"))
    for task in tasks:
        try:
            call(ecs.stop_task, cluster=cluster, task=task, reason="Load-test stand reaper")
        except Exception as error:
            # ECS can drop a task from its inventory after ListTasks has returned it.
            message = str(error).lower()
            if error_code(error) not in {"ClientException", "InvalidParameterException"} or (
                "task" not in message or "not found" not in message
            ):
                raise


def delete_alb(elb, name):
    response = call(elb.describe_load_balancers, Names=[name]) or {}
    for lb in response.get("LoadBalancers", ()):
        if lb["LoadBalancerName"] != name or lb["Type"] != "application":
            continue
        arn = lb["LoadBalancerArn"]
        tags = call(elb.describe_tags, ResourceArns=[arn]) or {}
        if any(item["ResourceArn"] == arn and is_stand(item["Tags"]) for item in tags.get("TagDescriptions", ())):
            call(elb.delete_load_balancer, LoadBalancerArn=arn)


def delete_endpoints(ec2, ids):
    # Submit one ID at a time so an already removed endpoint cannot mask a live one.
    for endpoint in ids:
        response = call(ec2.delete_vpc_endpoints, VpcEndpointIds=[endpoint]) or {}
        failures = [item for item in response.get("Unsuccessful", ()) if item["Error"]["Code"] not in MISSING]
        if failures:
            raise RuntimeError(f"Endpoint deletion failed: {failures}")


def database_status(rds, db_id):
    response = call(rds.describe_db_instances, DBInstanceIdentifier=db_id) or {}
    return next((db["DBInstanceStatus"] for db in response.get("DBInstances", ())), None)


def stop_database(rds, db_id):
    try:
        call(rds.stop_db_instance, DBInstanceIdentifier=db_id)
    except Exception as error:
        if error_code(error) not in DB_INVALID_STATE or database_status(rds, db_id) not in {
            None, "stopping", "stopped", "deleting",
        }:
            raise


def delete_database(rds, db_id, context):
    while True:
        try:
            call(rds.delete_db_instance, DBInstanceIdentifier=db_id, SkipFinalSnapshot=True,
                 DeleteAutomatedBackups=True)
            return
        except Exception as error:
            if error_code(error) not in DB_INVALID_STATE:
                raise
            status = database_status(rds, db_id)
            if status in {None, "deleting"}:
                return
            # A final run can be the first invocation and have just initiated a stop.
            if status != "stopping" or context is None or context.get_remaining_time_in_millis() < 20_000:
                raise
            time.sleep(5)


def delete_snapshots(rds):
    snapshots = list(pages(rds.describe_db_snapshots, "DBSnapshots", {"Marker": "Marker"}, SnapshotType="manual"))
    for snapshot in snapshots:
        identifier = snapshot["DBSnapshotIdentifier"]
        if (identifier.startswith(STAND) and is_stand(snapshot.get("TagList", ()))
                and snapshot.get("Status") not in {"deleting", "deleted"}):
            call(rds.delete_db_snapshot, DBSnapshotIdentifier=identifier)


def empty_bucket(s3, bucket):
    objects = []
    params = {"Bucket": bucket}
    # Finish listing before deleting so the version markers remain valid throughout pagination.
    while page := call(s3.list_object_versions, **params):
        objects.extend({"Key": entry["Key"], "VersionId": entry["VersionId"]}
                       for kind in ("Versions", "DeleteMarkers") for entry in page.get(kind, ()))
        if not page.get("IsTruncated"):
            break
        params["KeyMarker"] = page["NextKeyMarker"]
        params.pop("VersionIdMarker", None)
        if page.get("NextVersionIdMarker") is not None:
            params["VersionIdMarker"] = page["NextVersionIdMarker"]
    for batch in batched(objects, 1000):
        response = call(s3.delete_objects, Bucket=bucket, Delete={"Objects": list(batch), "Quiet": True}) or {}
        failures = [item for item in response.get("Errors", ()) if item["Code"] not in MISSING]
        if failures:
            raise RuntimeError(f"S3 deletion failed for {len(failures)} object versions: {failures[0]['Code']}")


def delete_images(ecr, repositories):
    for repo in repositories:
        ids = pages(ecr.list_images, "imageIds", repositoryName=repo)
        digests = list(dict.fromkeys(image["imageDigest"] for image in ids))
        while digests:
            referenced = []
            for batch in batched(digests, 100):
                response = call(ecr.batch_delete_image, repositoryName=repo,
                                imageIds=[{"imageDigest": digest} for digest in batch]) or {}
                for item in response.get("failures", ()):
                    code = item["failureCode"]
                    if code == "ImageReferencedByManifestList":
                        referenced.append(item["imageId"]["imageDigest"])
                    elif code != "ImageNotFound":
                        raise RuntimeError(f"ECR deletion failed in {repo}: {item}")
            if len(referenced) == len(digests):
                raise RuntimeError(f"ECR manifest references still prevent deletion in {repo}")
            digests = referenced


def delete_logs(logs, reaper_log):
    prefix = f"/{STAND}/"
    for group in list(pages(logs.describe_log_groups, "logGroups", logGroupNamePrefix=prefix)):
        name = group["logGroupName"]
        if name.startswith(prefix) and name != reaper_log:
            call(logs.delete_log_group, logGroupName=name)


def handler(event, context, clients=None):
    if any(record.get("EventSource") == "aws:sns" or "Sns" in record for record in event.get("Records", ())):
        event = {"mode": "reap", "reason": "budget"}
    mode, reason = event["mode"], event["reason"]
    if mode not in {"reap", "final"}:
        raise ValueError(f"Unknown reaper mode: {mode}")

    if clients is None:
        import boto3

        clients = {name: boto3.client(name) for name in (
            "application-autoscaling", "ecs", "elbv2", "ec2", "rds", "secretsmanager", "s3", "ecr", "logs", "budgets",
        )}

    env = os.environ
    cluster = env["CLUSTER_ARN"]
    service = env.get("APP_SERVICE", "eb-loadtest-app")
    db_id = env["DB_ID"]
    ecs, rds = clients["ecs"], clients["rds"]
    steps = [
        ("scale-down", lambda: scale_down(clients["application-autoscaling"], cluster, service)),
        ("desired-zero", lambda: call(ecs.update_service, cluster=cluster, service=service, desiredCount=0)),
        ("stop-tasks", lambda: stop_tasks(ecs, cluster)),
        ("delete-alb", lambda: delete_alb(clients["elbv2"], env["ALB_NAME"])),
        ("delete-endpoints", lambda: delete_endpoints(clients["ec2"], json.loads(env["ENDPOINT_IDS"]))),
        ("stop-rds", lambda: stop_database(rds, db_id)),
    ]
    if mode == "final":
        steps.extend([
            ("delete-rds", lambda: delete_database(rds, db_id, context)),
            ("delete-snapshots", lambda: delete_snapshots(rds)),
            ("delete-secret", lambda: call(clients["secretsmanager"].delete_secret, SecretId=env["DB_SECRET_ARN"],
                                           ForceDeleteWithoutRecovery=True)),
            ("empty-bucket", lambda: empty_bucket(clients["s3"], env["RESULTS_BUCKET"])),
            ("delete-images", lambda: delete_images(clients["ecr"], json.loads(env["REPOSITORIES"]))),
            ("delete-logs", lambda: delete_logs(clients["logs"], env["REAPER_LOG"])),
            ("delete-budget", lambda: call(clients["budgets"].delete_budget, AccountId=env["ACCOUNT_ID"], BudgetName=STAND)),
        ])

    actions, errors = [], []
    for action, operation in steps:
        try:
            operation()
        except Exception as error:
            error.add_note(action)
            errors.append(error)
        else:
            actions.append(action)
    if errors:
        raise ExceptionGroup("Load-test stand cleanup failed", errors)
    return {"mode": mode, "reason": reason, "actions": actions}
