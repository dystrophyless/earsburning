mock_provider "aws" {}

variables {
  admin_cidrs  = ["203.0.113.10/32"]
  budget_email = "alerts@example.test"
}

run "server_and_ports" {
  command = apply

  assert {
    condition = (
      var.region == "ap-south-1" &&
      aws_lightsail_instance.server.blueprint_id == "ubuntu_24_04" &&
      aws_lightsail_instance.server.bundle_id == "small_3_1" &&
      aws_lightsail_instance.server.ip_address_type == "ipv4" &&
      aws_lightsail_instance.server.availability_zone == "ap-south-1a"
    )
    error_message = "Server must be IPv4-only ubuntu_24_04 small_3_1 in ap-south-1a."
  }

  assert {
    condition = (
      length(aws_lightsail_instance_public_ports.server.port_info) == 3 &&
      one([
        for p in aws_lightsail_instance_public_ports.server.port_info : p
        if p.from_port == 80 && p.to_port == 80
      ]).cidrs == toset(["0.0.0.0/0"]) &&
      one([
        for p in aws_lightsail_instance_public_ports.server.port_info : p
        if p.from_port == 443 && p.to_port == 443
      ]).cidrs == toset(["0.0.0.0/0"]) &&
      one([
        for p in aws_lightsail_instance_public_ports.server.port_info : p
        if p.from_port == 22 && p.to_port == 22
      ]).cidrs == toset(["203.0.113.10/32"]) &&
      one([
        for p in aws_lightsail_instance_public_ports.server.port_info : p
        if p.from_port == 22 && p.to_port == 22
      ]).cidr_list_aliases == toset(["lightsail-connect"])
    )
    error_message = "Only ports 80/443 may be open to all; port 22 must be restricted to admin_cidrs and lightsail-connect."
  }
}

run "bucket_encryption_lock_retention_and_iam" {
  command = apply

  assert {
    condition = (
      var.region == "ap-south-1" &&
      aws_s3_bucket.backups.object_lock_enabled == true &&
      aws_s3_bucket_public_access_block.backups.block_public_acls == true &&
      aws_s3_bucket_public_access_block.backups.block_public_policy == true &&
      aws_s3_bucket_public_access_block.backups.ignore_public_acls == true &&
      aws_s3_bucket_public_access_block.backups.restrict_public_buckets == true
    )
    error_message = "Backup bucket must be in ap-south-1, block all public access and enable Object Lock."
  }

  assert {
    condition = (
      one(aws_s3_bucket_server_side_encryption_configuration.backups.rule).apply_server_side_encryption_by_default[0].sse_algorithm == "AES256" &&
      aws_s3_bucket_versioning.backups.versioning_configuration[0].status == "Enabled" &&
      aws_s3_bucket_object_lock_configuration.backups.rule[0].default_retention[0].mode == "GOVERNANCE" &&
      aws_s3_bucket_object_lock_configuration.backups.rule[0].default_retention[0].days == 14
    )
    error_message = "Backup bucket must use AES256, versioning, and 14-day GOVERNANCE Object Lock."
  }

  assert {
    condition = (
      one(aws_s3_bucket_lifecycle_configuration.backups.rule).status == "Enabled" &&
      one(aws_s3_bucket_lifecycle_configuration.backups.rule).expiration[0].days == 14 &&
      one(aws_s3_bucket_lifecycle_configuration.backups.rule).noncurrent_version_expiration[0].noncurrent_days == 1 &&
      one(aws_s3_bucket_lifecycle_configuration.backups.rule).abort_incomplete_multipart_upload[0].days_after_initiation == 1
    )
    error_message = "Backup bucket lifecycle must expire objects at 14 days, old versions after 1 day, and abort incomplete uploads."
  }

  assert {
    condition = (
      one(jsondecode(aws_s3_bucket_policy.backups.policy).Statement).Effect == "Deny" &&
      one(jsondecode(aws_s3_bucket_policy.backups.policy).Statement).Condition.Bool["aws:SecureTransport"] == "false"
    )
    error_message = "Backup bucket policy must deny non-TLS requests."
  }

  assert {
    condition = (
      aws_iam_user.backup.name == "earsburning-backup" &&
      length(jsondecode(aws_iam_user_policy.backup.policy).Statement) == 1 &&
      jsondecode(aws_iam_user_policy.backup.policy).Statement[0].Effect == "Allow" &&
      jsondecode(aws_iam_user_policy.backup.policy).Statement[0].Action == "s3:PutObject" &&
      endswith(jsondecode(aws_iam_user_policy.backup.policy).Statement[0].Resource, "/db/*")
    )
    error_message = "Backup IAM user must only allow s3:PutObject on db/*."
  }
}

run "monthly_budget_without_probe" {
  command = plan

  assert {
    condition = (
      aws_budgets_budget.monthly.budget_type == "COST" &&
      aws_budgets_budget.monthly.limit_amount == "20" &&
      aws_budgets_budget.monthly.limit_unit == "USD" &&
      aws_budgets_budget.monthly.time_unit == "MONTHLY" &&
      aws_budgets_budget.monthly.cost_types[0].include_credit == false &&
      aws_budgets_budget.monthly.cost_types[0].include_refund == false &&
      one(aws_budgets_budget.monthly.notification).threshold == 100 &&
      one(aws_budgets_budget.monthly.notification).threshold_type == "PERCENTAGE" &&
      one(aws_budgets_budget.monthly.notification).notification_type == "ACTUAL" &&
      one(aws_budgets_budget.monthly.notification).subscriber_email_addresses == toset(["alerts@example.test"]) &&
      length(aws_budgets_budget.probe) == 0
    )
    error_message = "Monthly budget must be $20 excluding credits and refunds, with no probe budget by default."
  }
}

run "probe_budget_when_set" {
  command = plan

  variables {
    budget_probe_usd = 1
  }

  assert {
    condition = (
      length(aws_budgets_budget.probe) == 1 &&
      aws_budgets_budget.probe[0].limit_amount == "1" &&
      aws_budgets_budget.probe[0].limit_unit == "USD" &&
      aws_budgets_budget.probe[0].time_unit == "MONTHLY" &&
      aws_budgets_budget.probe[0].cost_types[0].include_credit == false &&
      aws_budgets_budget.probe[0].cost_types[0].include_refund == false &&
      one(aws_budgets_budget.probe[0].notification).threshold == 100 &&
      one(aws_budgets_budget.probe[0].notification).threshold_type == "PERCENTAGE" &&
      one(aws_budgets_budget.probe[0].notification).notification_type == "ACTUAL" &&
      one(aws_budgets_budget.probe[0].notification).subscriber_email_addresses == toset(["alerts@example.test"])
    )
    error_message = "Probe budget must mirror the monthly budget using budget_probe_usd."
  }
}

run "rejects_open_admin_cidr" {
  command = plan

  variables {
    admin_cidrs = ["0.0.0.0/0"]
  }

  expect_failures = [
    var.admin_cidrs,
  ]
}
