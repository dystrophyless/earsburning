# External app health probe and staged replacement of the Route 53 alarm (#310).

variable "outage_probe_stage" {
  type        = string
  description = "External outage probe rollout stage: probe, switch, or retire."
  default     = "probe"
  nullable    = false

  validation {
    condition     = contains(["probe", "switch", "retire"], var.outage_probe_stage)
    error_message = "outage_probe_stage must be probe, switch, or retire."
  }
}

output "outage_probe_stage" {
  value = var.outage_probe_stage
}

locals {
  probe_name        = "earsburning-prod-app-probe"
  probe_namespace   = "earsburning/Probe"
  probe_metric_name = "AppHealthz"
  probe_description = "External probe of https://app.earsburning.app/healthz from us-east-1 every 10 s. ALARM: every probe failed in 3 consecutive 10 s slots or the probe stopped reporting; the app host is unreachable or unmonitored. OK: probes succeed. Runbook: Production SLOs and alerts."
  probe_stage       = var.outage_probe_stage == "probe"
  probe_tags        = { Issue = "310", Stage = "production" }
}

data "archive_file" "app_probe" {
  count       = local.alarm_count
  type        = "zip"
  source_file = "${path.module}/probe_lambda/handler.py"
  output_path = "${path.module}/.terraform/probe_lambda.zip"
}

resource "aws_cloudwatch_log_group" "app_probe" {
  provider          = aws.us_east_1
  count             = local.alarm_count
  name              = "/aws/lambda/${local.probe_name}"
  retention_in_days = 14
  tags              = local.probe_tags
}

resource "aws_iam_role" "app_probe" {
  provider = aws.us_east_1
  count    = local.alarm_count
  name     = local.probe_name
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Action = "sts:AssumeRole", Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }
  }] })
  tags = local.probe_tags
}

resource "aws_iam_role_policy" "app_probe" {
  provider = aws.us_east_1
  count    = local.alarm_count
  name     = local.probe_name
  role     = aws_iam_role.app_probe[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Action    = "cloudwatch:PutMetricData"
        Resource  = "*"
        Condition = { StringEquals = { "cloudwatch:namespace" = local.probe_namespace } }
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.app_probe[0].arn}:*"
      },
    ]
  })
}

resource "aws_lambda_function" "app_probe" {
  provider         = aws.us_east_1
  count            = local.alarm_count
  function_name    = local.probe_name
  role             = aws_iam_role.app_probe[0].arn
  runtime          = "python3.12"
  architectures    = ["arm64"]
  handler          = "handler.handler"
  filename         = data.archive_file.app_probe[0].output_path
  source_code_hash = data.archive_file.app_probe[0].output_base64sha256
  memory_size      = 128
  timeout          = 730
  environment {
    variables = {
      PROBE_URL        = "https://${local.hosts.app}/healthz"
      METRIC_NAMESPACE = local.probe_namespace
      METRIC_NAME      = local.probe_metric_name
      METRIC_HOST      = local.hosts.app
    }
  }
  depends_on = [aws_iam_role_policy.app_probe]
  tags       = local.probe_tags
}

resource "aws_lambda_function_event_invoke_config" "app_probe" {
  provider                     = aws.us_east_1
  count                        = local.alarm_count
  function_name                = aws_lambda_function.app_probe[0].function_name
  maximum_retry_attempts       = 0
  maximum_event_age_in_seconds = 300
}

resource "aws_cloudwatch_event_rule" "app_probe" {
  provider            = aws.us_east_1
  count               = local.alarm_count
  name                = local.probe_name
  schedule_expression = "cron(0/10 * * * ? *)"
  tags                = local.probe_tags
}

resource "aws_lambda_permission" "app_probe" {
  provider      = aws.us_east_1
  count         = local.alarm_count
  statement_id  = "AllowEventBridgeProbe"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.app_probe[0].function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.app_probe[0].arn
}

resource "aws_cloudwatch_event_target" "app_probe" {
  provider = aws.us_east_1
  count    = local.alarm_count
  rule     = aws_cloudwatch_event_rule.app_probe[0].name
  arn      = aws_lambda_function.app_probe[0].arn
  retry_policy {
    maximum_retry_attempts       = 2
    maximum_event_age_in_seconds = 300
  }
  depends_on = [aws_lambda_function_event_invoke_config.app_probe, aws_lambda_permission.app_probe]
}

resource "aws_cloudwatch_metric_alarm" "unreachable_shadow" {
  provider            = aws.us_east_1
  count               = local.probe_stage ? local.alarm_count : 0
  alarm_name          = "earsburning-prod-unreachable-shadow"
  alarm_description   = local.probe_description
  namespace           = local.probe_namespace
  metric_name         = local.probe_metric_name
  dimensions          = { Host = local.hosts.app }
  statistic           = "Maximum"
  period              = 10
  evaluation_periods  = 3
  datapoints_to_alarm = 3
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  alarm_actions       = []
  ok_actions          = []
  tags                = local.probe_tags
  depends_on          = [aws_cloudwatch_event_target.app_probe]
}
