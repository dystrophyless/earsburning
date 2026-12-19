mock_provider "aws" {
  override_during = plan

  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }
  mock_data "aws_availability_zones" {
    defaults = { names = ["eu-central-1a", "eu-central-1b"] }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::eb-loadtest-results-test" }
  }
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:eu-central-1:123456789012:eb-loadtest-reaper" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:eu-central-1:123456789012:function:eb-loadtest-reaper" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:eu-central-1:123456789012:log-group:/eb-loadtest/reaper" }
  }
  mock_resource "aws_vpc_endpoint" {
    defaults = { id = "vpce-0123456789abcdef0" }
  }
  mock_resource "aws_db_instance" {
    defaults = { arn = "arn:aws:rds:eu-central-1:123456789012:db:eb-loadtest" }
  }
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:eb-loadtest/db-AbCdEf" }
  }
  mock_resource "aws_ecr_repository" {
    defaults = { arn = "arn:aws:ecr:eu-central-1:123456789012:repository/eb-loadtest/test" }
  }
}

mock_provider "archive" {}
mock_provider "random" {}
mock_provider "tls" {}
mock_provider "time" {
  override_during = plan

  mock_resource "time_static" {
    defaults = { rfc3339 = "2026-12-19T00:00:00Z" }
  }
}

run "lifecycle_plan" {
  command = plan

  variables {
    budget_alert_email   = "operator@example.invalid"
    stand_lifetime_hours = 24
    final_cleanup_hours  = 48
  }

  assert {
    condition = (
      aws_budgets_budget.stand.name == "eb-loadtest" &&
      aws_budgets_budget.stand.budget_type == "COST" &&
      aws_budgets_budget.stand.limit_amount == "60" &&
      aws_budgets_budget.stand.limit_unit == "USD" &&
      toset(one(aws_budgets_budget.stand.cost_filter).values) == toset(["user:Stand$eb-loadtest"]) &&
      toset([for n in aws_budgets_budget.stand.notification : "${n.notification_type}:${n.threshold}"]) ==
      toset(["ACTUAL:50", "ACTUAL:80", "ACTUAL:100", "FORECASTED:100"]) &&
      alltrue([for n in aws_budgets_budget.stand.notification : (
        n.threshold_type == "PERCENTAGE" &&
        toset(n.subscriber_email_addresses) == toset([var.budget_alert_email]) &&
        toset(n.subscriber_sns_topic_arns) == (n.threshold == 100 ? toset([aws_sns_topic.reaper.arn]) : toset([]))
      )])
    )
    error_message = "The stand budget must notify the operator at all four thresholds and publish both 100% alerts."
  }

  assert {
    condition = (
      aws_sns_topic_subscription.reaper.topic_arn == aws_sns_topic.reaper.arn &&
      aws_sns_topic_subscription.reaper.endpoint == aws_lambda_function.reaper.arn &&
      aws_lambda_permission.reaper_sns.source_arn == aws_sns_topic.reaper.arn &&
      jsondecode(aws_sns_topic_policy.reaper.policy).Statement[0].Principal.Service == "budgets.amazonaws.com"
    )
    error_message = "The budget topic must allow AWS Budgets to publish and deliver to the reaper."
  }

  assert {
    condition = (
      aws_scheduler_schedule.reaper["expiry"].schedule_expression == "at(2026-12-20T00:00:00)" &&
      aws_scheduler_schedule.reaper["final"].schedule_expression == "at(2026-12-22T00:00:00)" &&
      aws_scheduler_schedule.reaper["final-backup"].schedule_expression == "at(2026-12-22T12:00:00)" &&
      timecmp(local.reaper_schedules["final-backup"].at, timeadd(local.created_at, "168h")) < 0 &&
      alltrue([for name, schedule in aws_scheduler_schedule.reaper : (
        one(one(schedule.target).retry_policy).maximum_event_age_in_seconds == 86400 &&
        one(one(schedule.target).retry_policy).maximum_retry_attempts == 185 &&
        jsondecode(one(schedule.target).input).mode == (name == "expiry" ? "reap" : "final") &&
        jsondecode(one(schedule.target).input).reason == (name == "expiry" ? "expiry" : "final")
      )])
    )
    error_message = "All three UTC schedules must use the right time, event payload and retry policy."
  }

  assert {
    condition = (
      anytrue([for s in jsondecode(aws_iam_role_policy.reaper.policy).Statement :
        s.Resource == local.results_bucket_arn && try(contains(s.Action, "s3:ListBucket") && contains(s.Action, "s3:ListBucketVersions"), false)
      ]) &&
      anytrue([for s in jsondecode(aws_iam_role_policy.reaper.policy).Statement :
        s.Resource == "${local.results_bucket_arn}/*" && try(contains(s.Action, "s3:DeleteObject") && contains(s.Action, "s3:DeleteObjectVersion"), false)
      ])
    )
    error_message = "The reaper needs both bucket listing permissions and both object deletion permissions on their respective ARNs."
  }
}
