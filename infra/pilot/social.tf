# X, Threads, LinkedIn and G2 through Monid in production (#239). Enable with var.social_sources after
# setting the earsburning/prod/monid-key value (reddit.tf). See docs/infra/RUNBOOKS.md.

# One alarm per structured event in discover/events.py ALARMED, sent to the production alert topic.
locals {
  social_alarmed = local.monid_on && local.app_on ? toset([
    "monid_key_rejected", "monid_daily_budget_reached", "source_secret_missing"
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
  alarm_description   = "Monid source event ${each.key} in production logs. Runbook: Monid sources."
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
