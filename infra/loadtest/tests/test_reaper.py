import importlib.util
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


MODULE = Path(__file__).resolve().parents[1] / "reaper" / "reaper.py"
spec = importlib.util.spec_from_file_location("stand_reaper", MODULE)
reaper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reaper)


class AwsError(Exception):
    def __init__(self, code):
        self.response = {"Error": {"Code": code}}
        super().__init__(code)


class ReaperTests(unittest.TestCase):
    def setUp(self):
        self.alb = "arn:aws:elasticloadbalancing:eu-central-1:123:loadbalancer/app/eb-loadtest/1"
        self.tags = [{"Key": "Stand", "Value": "eb-loadtest"}]
        self.env = {
            "ACCOUNT_ID": "123", "CLUSTER_ARN": "arn:aws:ecs:eu-central-1:123:cluster/eb-loadtest",
            "ALB_NAME": "eb-loadtest", "ENDPOINT_IDS": '["vpce-1"]', "DB_ID": "eb-loadtest",
            "DB_SECRET_ARN": "stand-secret-arn", "RESULTS_BUCKET": "stand-bucket",
            "REPOSITORIES": '["eb-loadtest/app"]', "REAPER_LOG": "/eb-loadtest/reaper",
        }
        patcher = patch.dict("os.environ", self.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.sdk = Mock()
        self.clients = {
            "application-autoscaling": self.sdk.scaling, "ecs": self.sdk.ecs, "elbv2": self.sdk.elb,
            "ec2": self.sdk.ec2, "rds": self.sdk.rds, "secretsmanager": self.sdk.secrets,
            "s3": self.sdk.s3, "ecr": self.sdk.ecr, "logs": self.sdk.logs, "budgets": self.sdk.budgets,
        }
        self.sdk.scaling.describe_scalable_targets.return_value = {"ScalableTargets": [{}]}
        self.sdk.ecs.list_tasks.side_effect = lambda **kw: (
            {"taskArns": ["task-2"]} if "nextToken" in kw else {"taskArns": ["task-1"], "nextToken": "next"}
        )
        self.sdk.elb.describe_load_balancers.return_value = {"LoadBalancers": [
            {"LoadBalancerName": "eb-loadtest", "Type": "application", "LoadBalancerArn": self.alb},
        ]}
        self.sdk.elb.describe_tags.return_value = {"TagDescriptions": [{"ResourceArn": self.alb, "Tags": self.tags}]}
        self.sdk.ec2.delete_vpc_endpoints.return_value = {}
        self.sdk.rds.describe_db_snapshots.return_value = {"DBSnapshots": [
            {"DBSnapshotIdentifier": "eb-loadtest-backup", "TagList": self.tags},
            {"DBSnapshotIdentifier": "eb-loadtest-untagged", "TagList": []},
            {"DBSnapshotIdentifier": "other-backup", "TagList": self.tags},
        ]}
        self.sdk.s3.list_object_versions.return_value = {}
        self.sdk.ecr.list_images.return_value = {"imageIds": [
            {"imageDigest": "sha256:a", "imageTag": "one"}, {"imageDigest": "sha256:a", "imageTag": "two"},
        ]}
        self.sdk.ecr.batch_delete_image.return_value = {}
        self.sdk.logs.describe_log_groups.return_value = {"logGroups": [
            {"logGroupName": "/eb-loadtest/reaper"}, {"logGroupName": "/eb-loadtest/app"},
            {"logGroupName": "/unrelated"},
        ]}

    def final(self):
        return reaper.handler({"mode": "final", "reason": "final"}, None, self.clients)

    def test_sns_reaps_in_order_and_visits_all_task_pages(self):
        result = reaper.handler({"Records": [{"EventSource": "aws:sns", "Sns": {}}]}, None, self.clients)
        self.assertEqual(result, {"mode": "reap", "reason": "budget", "actions": [
            "scale-down", "desired-zero", "stop-tasks", "delete-alb", "delete-endpoints", "stop-rds",
        ]})
        read_operations = {"describe_scalable_targets", "list_tasks", "describe_load_balancers", "describe_tags"}
        mutations = [entry[0] for entry in self.sdk.mock_calls if entry[0].split(".")[-1] not in read_operations]
        self.assertEqual(mutations, ["scaling.register_scalable_target", "ecs.update_service", "ecs.stop_task",
                                     "ecs.stop_task", "elb.delete_load_balancer", "ec2.delete_vpc_endpoints",
                                     "rds.stop_db_instance"])
        self.assertEqual(self.sdk.scaling.register_scalable_target.call_args.kwargs["MaxCapacity"], 0)
        self.assertEqual(self.sdk.scaling.register_scalable_target.call_args.kwargs["MinCapacity"], 0)
        self.assertEqual(self.sdk.ecs.update_service.call_args.kwargs["desiredCount"], 0)

    def test_final_runs_after_missed_teardown(self):
        result = self.final()
        self.assertEqual(result["actions"][-7:], ["delete-rds", "delete-snapshots", "delete-secret", "empty-bucket",
                                                 "delete-images", "delete-logs", "delete-budget"])
        self.sdk.rds.delete_db_instance.assert_called_once_with(
            DBInstanceIdentifier="eb-loadtest", SkipFinalSnapshot=True, DeleteAutomatedBackups=True)
        self.sdk.rds.delete_db_snapshot.assert_called_once_with(DBSnapshotIdentifier="eb-loadtest-backup")
        self.sdk.secrets.delete_secret.assert_called_once_with(SecretId="stand-secret-arn", ForceDeleteWithoutRecovery=True)
        self.sdk.ecr.batch_delete_image.assert_called_once_with(repositoryName="eb-loadtest/app",
                                                               imageIds=[{"imageDigest": "sha256:a"}])
        self.sdk.logs.delete_log_group.assert_called_once_with(logGroupName="/eb-loadtest/app")
        self.sdk.budgets.delete_budget.assert_called_once_with(AccountId="123", BudgetName="eb-loadtest")

    def test_versioned_bucket_is_emptied_across_pages_and_final_is_repeatable(self):
        objects = {(f"object-{index}", version): version == "marker"
                   for index in range(2500) for version in ("older", "newer", "marker")}
        batches = []

        def list_versions(Bucket, KeyMarker=None, VersionIdMarker=None):
            self.assertEqual(Bucket, "stand-bucket")
            ordered = list(objects)
            offset = 0 if KeyMarker is None else ordered.index((KeyMarker, VersionIdMarker)) + 1
            entries = ordered[offset:offset + 773]
            page = {"Versions": [], "DeleteMarkers": [], "IsTruncated": offset + len(entries) < len(ordered)}
            for key, version in entries:
                page["DeleteMarkers" if objects[(key, version)] else "Versions"].append({"Key": key, "VersionId": version})
            if page["IsTruncated"]:
                page["NextKeyMarker"], page["NextVersionIdMarker"] = entries[-1]
            return page

        def delete_objects(Bucket, Delete):
            self.assertEqual(Bucket, "stand-bucket")
            batches.append(len(Delete["Objects"]))
            for obj in Delete["Objects"]:
                del objects[obj["Key"], obj["VersionId"]]
            return {}

        self.sdk.s3.list_object_versions.side_effect = list_versions
        self.sdk.s3.delete_objects.side_effect = delete_objects
        self.final()
        self.assertFalse(objects)
        self.assertEqual(batches, [1000] * 7 + [500])

        self.sdk.scaling.describe_scalable_targets.return_value = {}
        self.sdk.ecs.update_service.side_effect = AwsError("ServiceNotFoundException")
        self.sdk.ecs.list_tasks.side_effect = AwsError("ClusterNotFoundException")
        self.sdk.elb.describe_load_balancers.side_effect = AwsError("LoadBalancerNotFound")
        self.sdk.ec2.delete_vpc_endpoints.side_effect = AwsError("InvalidVpcEndpointId.NotFound")
        self.sdk.rds.stop_db_instance.side_effect = AwsError("DBInstanceNotFound")
        self.sdk.rds.delete_db_instance.side_effect = AwsError("DBInstanceNotFound")
        self.sdk.rds.describe_db_snapshots.return_value = {}
        self.sdk.secrets.delete_secret.side_effect = AwsError("ResourceNotFoundException")
        self.sdk.ecr.list_images.return_value = {}
        self.sdk.logs.describe_log_groups.return_value = {}
        self.sdk.budgets.delete_budget.side_effect = AwsError("NotFoundException")
        self.assertEqual(self.final()["mode"], "final")
        self.assertEqual(batches, [1000] * 7 + [500])
        self.sdk.rds.delete_db_snapshot.assert_called_once()

    def test_untagged_load_balancer_is_skipped(self):
        self.sdk.elb.describe_tags.return_value = {"TagDescriptions": [{"ResourceArn": self.alb, "Tags": []}]}
        self.final()
        self.sdk.elb.delete_load_balancer.assert_not_called()

    def test_already_stopped_or_deleting_database_is_success(self):
        self.sdk.rds.stop_db_instance.side_effect = AwsError("InvalidDBInstanceState")
        self.sdk.rds.delete_db_instance.side_effect = AwsError("InvalidDBInstanceState")
        self.sdk.rds.describe_db_instances.side_effect = [
            {"DBInstances": [{"DBInstanceStatus": "stopped"}]},
            {"DBInstances": [{"DBInstanceStatus": "deleting"}]},
        ]
        self.assertIn("delete-rds", self.final()["actions"])

    def test_ecr_retries_a_child_image_after_deleting_its_manifest_list(self):
        self.sdk.ecr.list_images.return_value = {"imageIds": [
            {"imageDigest": "sha256:child"}, {"imageDigest": "sha256:manifest"},
        ]}
        self.sdk.ecr.batch_delete_image.side_effect = [
            {"failures": [{"failureCode": "ImageReferencedByManifestList", "imageId": {"imageDigest": "sha256:child"}}]},
            {},
        ]
        self.final()
        self.assertEqual(self.sdk.ecr.batch_delete_image.call_count, 2)
        self.sdk.ecr.batch_delete_image.assert_called_with(repositoryName="eb-loadtest/app",
                                                          imageIds=[{"imageDigest": "sha256:child"}])


if __name__ == "__main__":
    unittest.main()
