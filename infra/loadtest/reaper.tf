data "aws_caller_identity" "reaper" {}
data "aws_partition" "reaper" {}

locals {
  reaper_name          = "eb-loadtest-reaper"
  reaper_partition     = data.aws_partition.reaper.partition
  reaper_account       = data.aws_caller_identity.reaper.account_id
  reaper_region        = "eu-central-1"
  reaper_budget_prefix = "arn:${local.reaper_partition}:budgets::${local.reaper_account}:"
  reaper_arn_prefix    = "${local.reaper_region}:${local.reaper_account}"
  reaper_cluster_arn   = "arn:${local.reaper_partition}:ecs:${local.reaper_arn_prefix}:cluster/eb-loadtest"
  reaper_elb_prefix    = "arn:${local.reaper_partition}:elasticloadbalancing:${local.reaper_arn_prefix}:loadbalancer/app/eb-loadtest"
  reaper_logs_prefix   = "arn:${local.reaper_partition}:logs:${local.reaper_arn_prefix}:log-group:/eb-loadtest/"
  reaper_tag_condition = { StringEquals = { "aws:ResourceTag/Stand" = "eb-loadtest" } }

  reaper_schedules = {
    expiry         = { at = local.expires_at, mode = "reap", reason = "expiry" }
    final          = { at = local.final_cleanup_at, mode = "final", reason = "final" }
    "final-backup" = { at = timeadd(local.final_cleanup_at, "12h"), mode = "final", reason = "final" }
  }
}

resource "aws_cloudwatch_log_group" "reaper" {
  name              = "/eb-loadtest/reaper"
  retention_in_days = 1
}

resource "aws_iam_role" "reaper" {
  name = local.reaper_name
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "reaper" {
  name = local.reaper_name
  role = aws_iam_role.reaper.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.reaper.arn}:log-stream:*"
      },
      {
        Effect = "Allow"
        Action = "application-autoscaling:RegisterScalableTarget"
        # AWS generates the target ARN independently of the ECS service name.
        Resource = "arn:${local.reaper_partition}:application-autoscaling:${local.reaper_arn_prefix}:scalable-target/*"
        Condition = { StringEquals = {
          "aws:ResourceTag/Stand"                      = "eb-loadtest"
          "application-autoscaling:service-namespace"  = "ecs"
          "application-autoscaling:scalable-dimension" = "ecs:service:DesiredCount"
        } }
      },
      {
        Effect    = "Allow"
        Action    = "ecs:UpdateService"
        Resource  = "arn:${local.reaper_partition}:ecs:${local.reaper_arn_prefix}:service/eb-loadtest/*"
        Condition = local.reaper_tag_condition
      },
      {
        Effect    = "Allow"
        Action    = "ecs:StopTask"
        Resource  = "arn:${local.reaper_partition}:ecs:${local.reaper_arn_prefix}:task/eb-loadtest/*"
        Condition = { ArnEquals = { "ecs:cluster" = local.reaper_cluster_arn } }
      },
      {
        Effect    = "Allow"
        Action    = "ecs:ListTasks"
        Resource  = "*"
        Condition = { ArnEquals = { "ecs:cluster" = local.reaper_cluster_arn } }
      },
      {
        Effect    = "Allow"
        Action    = ["application-autoscaling:DescribeScalableTargets", "elasticloadbalancing:DescribeLoadBalancers", "elasticloadbalancing:DescribeTags", "logs:DescribeLogGroups", "rds:DescribeDBInstances", "rds:DescribeDBSnapshots"]
        Resource  = "*"
        Condition = { StringEquals = { "aws:RequestedRegion" = local.reaper_region } }
      },
      {
        Effect    = "Allow"
        Action    = "elasticloadbalancing:DeleteLoadBalancer"
        Resource  = "${local.reaper_elb_prefix}/*"
        Condition = local.reaper_tag_condition
      },
      {
        Effect    = "Allow"
        Action    = "ec2:DeleteVpcEndpoints"
        Resource  = [for id in local.endpoint_ids : "arn:${local.reaper_partition}:ec2:${local.reaper_arn_prefix}:vpc-endpoint/${id}"]
        Condition = local.reaper_tag_condition
      },
      {
        Effect    = "Allow"
        Action    = ["rds:StopDBInstance", "rds:DeleteDBInstance"]
        Resource  = local.db_arn
        Condition = local.reaper_tag_condition
      },
      {
        Effect    = "Allow"
        Action    = "rds:DeleteDBSnapshot"
        Resource  = "arn:${local.reaper_partition}:rds:${local.reaper_arn_prefix}:snapshot:eb-loadtest*"
        Condition = local.reaper_tag_condition
      },
      {
        Effect    = "Allow"
        Action    = "secretsmanager:DeleteSecret"
        Resource  = local.db_secret_arn
        Condition = local.reaper_tag_condition
      },
      {
        Effect   = "Allow"
        Action   = ["s3:ListBucket", "s3:ListBucketVersions"]
        Resource = local.results_bucket_arn
      },
      {
        Effect   = "Allow"
        Action   = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
        Resource = "${local.results_bucket_arn}/*"
      },
      {
        Effect    = "Allow"
        Action    = ["ecr:ListImages", "ecr:BatchDeleteImage"]
        Resource  = [for repo in aws_ecr_repository.stand : repo.arn]
        Condition = local.reaper_tag_condition
      },
      {
        Effect    = "Allow"
        Action    = "logs:DeleteLogGroup"
        Resource  = "${local.reaper_logs_prefix}*"
        Condition = local.reaper_tag_condition
      },
      {
        Effect = "Allow"
        # The Budgets DeleteBudget API is authorized by ModifyBudget.
        Action    = "budgets:ModifyBudget"
        Resource  = "${local.reaper_budget_prefix}budget/eb-loadtest"
        Condition = local.reaper_tag_condition
      },
    ]
  })
}

data "archive_file" "reaper" {
  type        = "zip"
  source_file = "${path.module}/reaper/reaper.py"
  output_path = "${path.module}/.terraform/reaper.zip"
}

resource "aws_lambda_function" "reaper" {
  function_name    = local.reaper_name
  role             = aws_iam_role.reaper.arn
  runtime          = "python3.13"
  handler          = "reaper.handler"
  filename         = data.archive_file.reaper.output_path
  source_code_hash = data.archive_file.reaper.output_base64sha256
  timeout          = 900
  memory_size      = 512

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.reaper.name
  }

  environment {
    variables = {
      ACCOUNT_ID     = local.reaper_account
      CLUSTER_ARN    = local.reaper_cluster_arn
      ALB_NAME       = "eb-loadtest"
      ENDPOINT_IDS   = jsonencode(local.endpoint_ids)
      DB_ID          = local.db_id
      DB_SECRET_ARN  = local.db_secret_arn
      RESULTS_BUCKET = local.results_bucket
      REPOSITORIES   = jsonencode([for repo in aws_ecr_repository.stand : repo.name])
      REAPER_LOG     = aws_cloudwatch_log_group.reaper.name
    }
  }

  depends_on = [aws_iam_role_policy.reaper]
}

resource "aws_lambda_permission" "reaper_sns" {
  statement_id  = "AllowStandBudgetTopic"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.reaper.function_name
  principal     = "sns.amazonaws.com"
  source_arn    = aws_sns_topic.reaper.arn
}

resource "aws_sns_topic_subscription" "reaper" {
  topic_arn = aws_sns_topic.reaper.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.reaper.arn

  depends_on = [aws_lambda_permission.reaper_sns]
}

resource "aws_scheduler_schedule_group" "reaper" {
  name = local.reaper_name
}

resource "aws_iam_role" "reaper_scheduler" {
  name = "${local.reaper_name}-scheduler"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "scheduler.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = {
        StringEquals = { "aws:SourceAccount" = local.reaper_account }
        ArnEquals    = { "aws:SourceArn" = aws_scheduler_schedule_group.reaper.arn }
      }
    }]
  })
}

resource "aws_iam_role_policy" "reaper_scheduler" {
  name = "invoke-reaper"
  role = aws_iam_role.reaper_scheduler.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "lambda:InvokeFunction"
      Resource = aws_lambda_function.reaper.arn
    }]
  })
}

resource "aws_scheduler_schedule" "reaper" {
  for_each                     = local.reaper_schedules
  name                         = each.key
  group_name                   = aws_scheduler_schedule_group.reaper.name
  schedule_expression          = "at(${formatdate("YYYY-MM-DD'T'hh:mm:ss", each.value.at)})"
  schedule_expression_timezone = "UTC"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.reaper.arn
    role_arn = aws_iam_role.reaper_scheduler.arn
    input    = jsonencode({ mode = each.value.mode, reason = each.value.reason })

    retry_policy {
      maximum_event_age_in_seconds = 86400
      maximum_retry_attempts       = 185
    }
  }

  depends_on = [aws_iam_role_policy.reaper_scheduler]
}

output "reaper_function" {
  value = aws_lambda_function.reaper.function_name
}
