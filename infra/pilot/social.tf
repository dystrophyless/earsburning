# Threads and X collection in production (#192, #212). Enable with var.social_sources.
# Secret values are set out of band; Terraform never holds them. See docs/infra/RUNBOOKS.md.

resource "aws_secretsmanager_secret" "threads" {
  name                    = "earsburning/prod/threads-token"
  description             = "JSON {\"access_token\": ..., \"expires_at\": ISO time}. The app renews and rewrites it."
  recovery_window_in_days = 7
  tags                    = local.app_tags
}
resource "aws_secretsmanager_secret" "x" {
  name                    = "earsburning/prod/x-bearer"
  description             = "X API app Bearer Token as a plain string."
  recovery_window_in_days = 7
  tags                    = local.app_tags
}

# The app and the worker share the app task role: read both tokens, write only the renewed Threads token.
resource "aws_iam_role_policy" "app_social" {
  count = local.social_on ? 1 : 0
  name  = "social-secrets"
  role  = aws_iam_role.app_task.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = "secretsmanager:GetSecretValue", Resource = [aws_secretsmanager_secret.threads.arn, aws_secretsmanager_secret.x.arn] },
    { Effect = "Allow", Action = "secretsmanager:PutSecretValue", Resource = aws_secretsmanager_secret.threads.arn }
  ] })
}

# One alarm per structured event in discover/events.py ALARMED, sent to the production alert topic.
locals {
  social_alarmed = local.social_on && local.app_on ? toset([
    "threads_token_renewal_failed", "threads_credential_rejected", "x_credential_rejected",
    "x_daily_cap_reached", "source_secret_missing"
  ]) : toset([])
}
resource "aws_cloudwatch_log_metric_filter" "social" {
  for_each       = local.social_alarmed
  name           = "earsburning-prod-${each.key}"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "{ $.eb_event = \"${each.key}\" }"
  metric_transformation {
    name      = each.key
    namespace = "earsburning/Sources"
    value     = "1"
  }
}
resource "aws_cloudwatch_metric_alarm" "social" {
  for_each            = local.social_alarmed
  alarm_name          = "earsburning-prod-${each.key}"
  alarm_description   = "Threads or X event ${each.key} in production logs. Runbook: Threads and X sources."
  namespace           = "earsburning/Sources"
  metric_name         = each.key
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions
  tags                = local.app_tags
}
