# Production observability (#195): ADOT sidecar for traces and metrics, the
# earsburning-prod dashboard, SLO alarms and the SNS -> Telegram alert relay.

provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"
  default_tags {
    tags = {
      Project = "earsburning"
      Issue   = "36"
      Stage   = "pilot"
    }
  }
}

variable "oncall_hook_url" {
  type        = string
  default     = ""
  description = "Optional HTTPS hook of the read-only AI on-call responder. Empty sends alarms straight to Telegram."
}

locals {
  obs_tags   = { Issue = "195", Stage = "production" }
  alb_dim    = aws_lb.pilot.arn_suffix
  app_tg_dim = aws_lb_target_group.app.arn_suffix

  # Sidecar appended to the app task in app.tf. The app sends OTLP/HTTP spans to
  # 4318 and a StatsD latency metric to 8125; spans go to X-Ray, metrics to CloudWatch.
  app_adot = {
    name    = "adot", essential = false
    image   = "public.ecr.aws/aws-observability/aws-otel-collector:v0.51.0"
    cpu     = 0, memory = 192
    command = ["--config=env:AOT_CONFIG_CONTENT"]
    environment = [{ name = "AOT_CONFIG_CONTENT", value = yamlencode({
      receivers = {
        otlp   = { protocols = { http = { endpoint = "127.0.0.1:4318" } } }
        statsd = { endpoint = "127.0.0.1:8125", aggregation_interval = "60s" }
      }
      processors = { batch = { timeout = "5s" } }
      exporters = {
        awsxray = { region = "eu-central-1" }
        awsemf = {
          region                  = "eu-central-1", namespace = "earsburning/App"
          log_group_name          = aws_cloudwatch_log_group.app.name, log_stream_name = "metrics"
          dimension_rollup_option = "NoDimensionRollup"
        }
      }
      service = { pipelines = {
        traces  = { receivers = ["otlp"], processors = ["batch"], exporters = ["awsxray"] }
        metrics = { receivers = ["statsd"], exporters = ["awsemf"] }
      } }
    }) }]
    logConfiguration = local.app_logging
  }
  # Environment for the app container: where the sidecar listens.
  app_otel_env = [
    { name = "OTEL_EXPORTER_OTLP_ENDPOINT", value = "http://127.0.0.1:4318" },
    { name = "EB_STATSD", value = "127.0.0.1:8125" }
  ]
}

# Task role for the app task: only X-Ray writes and EMF metrics into the app log group.
resource "aws_iam_role" "app_task" {
  name               = "${local.app_name}-task"
  assume_role_policy = local.trust_ecs
  tags               = local.obs_tags
}
resource "aws_iam_role_policy" "app_task" {
  role = aws_iam_role.app_task.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["xray:PutTraceSegments", "xray:PutTelemetryRecords", "xray:GetSamplingRules", "xray:GetSamplingTargets"], Resource = "*" },
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"], Resource = local.app_logs }
  ] })
}

# 5xx rate shared by the alarm and the dashboard (#354). RequestCount is not the
# denominator: it omits requests rejected before a target is chosen but includes
# 502 and 504 failures, so the rate is built from response codes instead.
locals {
  error_rate_expression = "100*SUM([FILL(t5,0),FILL(e5,0)])/IF(SUM([FILL(t2,0),FILL(t3,0),FILL(t4,0),FILL(t5,0),FILL(e5,0)])>0, SUM([FILL(t2,0),FILL(t3,0),FILL(t4,0),FILL(t5,0),FILL(e5,0)]), 1)"
  error_rate_label      = "5xx % of handled requests"
  app_dims              = { LoadBalancer = local.alb_dim, TargetGroup = local.app_tg_dim }
  error_rate_inputs = {
    t2 = { name = "HTTPCode_Target_2XX_Count", dims = local.app_dims, label = "target 2xx", visible = false }
    t3 = { name = "HTTPCode_Target_3XX_Count", dims = local.app_dims, label = "target 3xx", visible = false }
    t4 = { name = "HTTPCode_Target_4XX_Count", dims = local.app_dims, label = "target 4xx", visible = false }
    t5 = { name = "HTTPCode_Target_5XX_Count", dims = local.app_dims, label = "target 5xx", visible = true }
    e5 = { name = "HTTPCode_ELB_5XX_Count", dims = { LoadBalancer = local.alb_dim }, label = "ALB 5xx", visible = true }
  }
}

# Dashboard
resource "aws_cloudwatch_dashboard" "prod" {
  dashboard_name = "earsburning-prod"
  dashboard_body = jsonencode({ widgets = concat([
    { type = "metric", x = 0, y = 0, width = 12, height = 6, properties = {
      title   = "Requests per minute", region = "eu-central-1", stat = "Sum", period = 60, view = "timeSeries"
      metrics = [["AWS/ApplicationELB", "RequestCount", "LoadBalancer", local.alb_dim, "TargetGroup", local.app_tg_dim]]
    } },
    { type = "metric", x = 12, y = 0, width = 12, height = 6, properties = {
      title = "Target response time (s)", region = "eu-central-1", period = 60, view = "timeSeries"
      metrics = [for p in ["p50", "p95", "p99"] :
      ["AWS/ApplicationELB", "TargetResponseTime", "LoadBalancer", local.alb_dim, "TargetGroup", local.app_tg_dim, { stat = p, label = p }]]
      annotations = { horizontal = [{ label = "p95 SLO", value = 1 }] }
    } },
    { type = "metric", x = 0, y = 6, width = 12, height = 6, properties = {
      title = "5xx", region = "eu-central-1", period = 60, view = "timeSeries"
      metrics = concat(
        [for id, m in local.error_rate_inputs : concat(
          ["AWS/ApplicationELB", m.name],
          flatten([for k, v in m.dims : [k, v]]),
          [{ stat = "Sum", id = id, label = m.label, visible = m.visible }]
        )],
        [[{ expression = local.error_rate_expression, label = local.error_rate_label, id = "rate", yAxis = "right" }]]
      )
    } },
    { type = "metric", x = 12, y = 6, width = 12, height = 6, properties = {
      title = "Healthy targets and running tasks", region = "eu-central-1", period = 60, view = "timeSeries"
      metrics = [
        ["AWS/ApplicationELB", "HealthyHostCount", "LoadBalancer", local.alb_dim, "TargetGroup", local.app_tg_dim, { stat = "Minimum", label = "healthy targets" }],
        ["AWS/ECS", "CPUUtilization", "ClusterName", aws_ecs_cluster.pilot.name, "ServiceName", local.app_name, { stat = "SampleCount", label = "running tasks (CPU samples)" }]
      ]
    } },
    { type = "metric", x = 0, y = 12, width = 12, height = 6, properties = {
      title   = "Database connections", region = "eu-central-1", stat = "Maximum", period = 60, view = "timeSeries"
      metrics = [["AWS/RDS", "DatabaseConnections", "DBInstanceIdentifier", aws_db_instance.app.identifier]]
    } },
    { type = "metric", x = 12, y = 12, width = 12, height = 6, properties = {
      title   = "App latency from ADOT (ms)", region = "eu-central-1", period = 60, view = "timeSeries"
      metrics = [["earsburning/App", "app_latency", { stat = "p95", label = "p95 (all statuses)" }]]
    } }
    ], local.app_on ? [{ type = "alarm", x = 0, y = 18, width = 24, height = 3, properties = {
      title  = "SLO alarms"
      alarms = [for a in concat(aws_cloudwatch_metric_alarm.down, aws_cloudwatch_metric_alarm.errors, aws_cloudwatch_metric_alarm.latency) : a.arn]
      } }] : [], local.app_on ? [{ type = "metric", x = 0, y = 21, width = 12, height = 6, properties = {
      title = "Service CPU and memory (%)", region = "eu-central-1", period = 60, view = "timeSeries"
      metrics = [
        ["AWS/ECS", "CPUUtilization", "ClusterName", aws_ecs_cluster.pilot.name, "ServiceName", local.app_name, { stat = "Average", label = "CPU average" }],
        ["AWS/ECS", "CPUUtilization", "ClusterName", aws_ecs_cluster.pilot.name, "ServiceName", local.app_name, { stat = "Maximum", label = "CPU maximum" }],
        ["AWS/ECS", "MemoryUtilization", "ClusterName", aws_ecs_cluster.pilot.name, "ServiceName", local.app_name, { stat = "Average", label = "Memory average" }],
        ["AWS/ECS", "MemoryUtilization", "ClusterName", aws_ecs_cluster.pilot.name, "ServiceName", local.app_name, { stat = "Maximum", label = "Memory maximum" }]
      ]
      } }] : [], local.app_on ? [{ type = "metric", x = 12, y = 21, width = 12, height = 6, properties = {
      title   = local.probe_stage ? "External probe (Route 53, us-east-1)" : "External probe (Lambda, us-east-1)"
      region  = "us-east-1", stat = "Minimum", period = 60, view = "timeSeries"
      metrics = local.probe_stage ? [["AWS/Route53", "HealthCheckStatus", "HealthCheckId", aws_route53_health_check.app[0].id]] : [[local.probe_namespace, local.probe_metric_name, "Host", local.hosts.app]]
  } }] : []) })
}

# Alerts: CloudWatch alarm -> SNS -> Lambda -> Telegram.
resource "aws_sns_topic" "alerts" {
  name = "earsburning-prod-alerts"
  tags = local.obs_tags
}
resource "aws_secretsmanager_secret" "alerts" {
  name                    = "earsburning-alerts-telegram"
  description             = "JSON {\"bot_token\": ..., \"chat_id\": ...} for production alerts; value set out of band."
  recovery_window_in_days = 7
  tags                    = local.obs_tags
}

locals {
  alarm_actions = [aws_sns_topic.alerts.arn]
  # Alarms exist only while the app service runs (app_release set).
  alarm_count = local.app_on ? 1 : 0
}

resource "aws_cloudwatch_metric_alarm" "down" {
  count               = local.alarm_count
  alarm_name          = "earsburning-prod-down"
  alarm_description   = "Production app has no healthy target behind the ALB (1 min). Runbook: Production SLOs and alerts."
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HealthyHostCount"
  dimensions          = { LoadBalancer = local.alb_dim, TargetGroup = local.app_tg_dim }
  statistic           = "Minimum"
  period              = 60
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  alarm_actions       = local.alarm_actions
  ok_actions          = local.alarm_actions
  tags                = local.obs_tags
}

resource "aws_cloudwatch_metric_alarm" "errors" {
  count               = local.alarm_count
  alarm_name          = "earsburning-prod-5xx"
  alarm_description   = "More than 5% of handled requests (app responses plus load-balancer 5xx) failed with 5xx for 2 consecutive minutes."
  evaluation_periods  = 2
  datapoints_to_alarm = 2
  threshold           = 5
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions
  ok_actions          = local.alarm_actions
  metric_query {
    id          = "rate"
    expression  = local.error_rate_expression
    label       = local.error_rate_label
    return_data = true
  }
  dynamic "metric_query" {
    for_each = local.error_rate_inputs
    content {
      id = metric_query.key
      metric {
        namespace   = "AWS/ApplicationELB"
        metric_name = metric_query.value.name
        dimensions  = metric_query.value.dims
        period      = 60
        stat        = "Sum"
      }
    }
  }
  tags = local.obs_tags
}

resource "aws_cloudwatch_metric_alarm" "latency" {
  count               = local.alarm_count
  alarm_name          = "earsburning-prod-p95-latency"
  alarm_description   = "Production p95 target response time above 1 s for 3 consecutive minutes."
  namespace           = "AWS/ApplicationELB"
  metric_name         = "TargetResponseTime"
  dimensions          = { LoadBalancer = local.alb_dim, TargetGroup = local.app_tg_dim }
  extended_statistic  = "p95"
  period              = 60
  evaluation_periods  = 3
  datapoints_to_alarm = 3
  threshold           = 1
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions
  ok_actions          = local.alarm_actions
  tags                = local.obs_tags
}

# Relay Lambda
data "archive_file" "alert_lambda" {
  type        = "zip"
  source_file = "${path.module}/alert_lambda/handler.py"
  output_path = "${path.module}/.terraform/alert_lambda.zip"
}
resource "aws_cloudwatch_log_group" "alert_lambda" {
  name              = "/aws/lambda/earsburning-prod-alerts"
  retention_in_days = 14
  tags              = local.obs_tags
}
resource "aws_iam_role" "alert_lambda" {
  name = "earsburning-prod-alerts"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Action = "sts:AssumeRole", Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }
  }] })
  tags = local.obs_tags
}
resource "aws_iam_role_policy" "alert_lambda" {
  role = aws_iam_role.alert_lambda.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.alert_lambda.arn}:*" },
    { Effect = "Allow", Action = "secretsmanager:GetSecretValue", Resource = aws_secretsmanager_secret.alerts.arn }
  ] })
}
resource "aws_lambda_function" "alerts" {
  function_name    = "earsburning-prod-alerts"
  role             = aws_iam_role.alert_lambda.arn
  runtime          = "python3.12"
  handler          = "handler.handler"
  filename         = data.archive_file.alert_lambda.output_path
  source_code_hash = data.archive_file.alert_lambda.output_base64sha256
  timeout          = 45
  memory_size      = 128
  environment {
    variables = {
      ALERT_SECRET_ARN = aws_secretsmanager_secret.alerts.arn
      ONCALL_HOOK_URL  = var.oncall_hook_url
      ONCALL_FUNCTION  = aws_lambda_function.oncall.function_name
    }
  }
  depends_on = [aws_iam_role_policy.alert_lambda, aws_iam_role_policy.alert_invokes_oncall, aws_cloudwatch_log_group.alert_lambda]
  tags       = local.obs_tags
}
resource "aws_lambda_permission" "alerts" {
  statement_id  = "AllowSns"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.alerts.function_name
  principal     = "sns.amazonaws.com"
  source_arn    = aws_sns_topic.alerts.arn
}
resource "aws_sns_topic_subscription" "alerts" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.alerts.arn
}

output "alerts_topic" { value = aws_sns_topic.alerts.arn }
output "alerts_secret" { value = aws_secretsmanager_secret.alerts.arn }

# External outage probe. Route 53 publishes health-check metrics in us-east-1.
resource "aws_route53_health_check" "app" {
  count             = var.outage_probe_stage == "retire" ? 0 : local.alarm_count
  type              = "HTTPS"
  fqdn              = local.hosts.app
  port              = 443
  resource_path     = "/healthz"
  request_interval  = 10
  failure_threshold = 3
  enable_sni        = true
  measure_latency   = false
  tags              = merge(local.obs_tags, { Name = "earsburning-prod-app-healthz" })
}

resource "aws_sns_topic" "alerts_us_east_1" {
  provider = aws.us_east_1
  count    = local.alarm_count
  name     = "earsburning-prod-alerts-us-east-1"
}

resource "aws_lambda_permission" "alerts_us_east_1" {
  count         = local.alarm_count
  statement_id  = "AllowSnsUsEast1"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.alerts.function_name
  principal     = "sns.amazonaws.com"
  source_arn    = aws_sns_topic.alerts_us_east_1[0].arn
}

resource "aws_sns_topic_subscription" "alerts_us_east_1" {
  provider  = aws.us_east_1
  count     = local.alarm_count
  topic_arn = aws_sns_topic.alerts_us_east_1[0].arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.alerts.arn

  depends_on = [aws_lambda_permission.alerts_us_east_1]
}

resource "aws_cloudwatch_metric_alarm" "unreachable" {
  provider            = aws.us_east_1
  count               = local.alarm_count
  alarm_name          = "earsburning-prod-unreachable"
  alarm_description   = local.probe_stage ? "External Route 53 probe of https://app.earsburning.app/healthz failed 3 times at 10 s intervals. Runbook: Production SLOs and alerts." : local.probe_description
  namespace           = local.probe_stage ? "AWS/Route53" : local.probe_namespace
  metric_name         = local.probe_stage ? "HealthCheckStatus" : local.probe_metric_name
  dimensions          = local.probe_stage ? { HealthCheckId = aws_route53_health_check.app[0].id } : { Host = local.hosts.app }
  statistic           = local.probe_stage ? "Minimum" : "Maximum"
  period              = local.probe_stage ? 60 : 10
  evaluation_periods  = local.probe_stage ? 1 : 3
  datapoints_to_alarm = local.probe_stage ? 1 : 3
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  alarm_actions       = [aws_sns_topic.alerts_us_east_1[0].arn]
  ok_actions          = [aws_sns_topic.alerts_us_east_1[0].arn]
  tags                = local.obs_tags

  depends_on = [aws_sns_topic_subscription.alerts_us_east_1, aws_cloudwatch_event_target.app_probe, aws_lambda_permission.app_probe]
}

output "unreachable_alarm" {
  value = local.app_on ? aws_cloudwatch_metric_alarm.unreachable[0].alarm_name : null
}
