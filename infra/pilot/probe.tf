# External app health probe (#310).

locals {
  probe_name        = "earsburning-prod-app-probe"
  probe_namespace   = "earsburning/Probe"
  probe_metric_name = "AppHealthz"
  probe_description = "External probe of https://app.earsburning.app/healthz from us-east-1 every 10 s. ALARM: every probe failed in 3 consecutive 10 s slots or the probe stopped reporting; the app host is unreachable or unmonitored. OK: probes succeed. Runbook: Production SLOs and alerts."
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
