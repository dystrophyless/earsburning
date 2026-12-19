resource "aws_sns_topic" "reaper" {
  name = "eb-loadtest-reaper"
}

resource "aws_sns_topic_policy" "reaper" {
  arn = aws_sns_topic.reaper.arn
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "budgets.amazonaws.com" }
      Action    = "sns:Publish"
      Resource  = aws_sns_topic.reaper.arn
      Condition = {
        StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.reaper.account_id }
        ArnLike      = { "aws:SourceArn" = "${local.reaper_budget_prefix}*" }
      }
    }]
  })
}

resource "aws_budgets_budget" "stand" {
  name         = "eb-loadtest"
  budget_type  = "COST"
  limit_amount = tostring(var.budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_filter {
    name   = "TagKeyValue"
    values = ["user:Stand$eb-loadtest"]
  }

  dynamic "notification" {
    for_each = {
      actual_50    = { threshold = 50, type = "ACTUAL" }
      actual_80    = { threshold = 80, type = "ACTUAL" }
      actual_100   = { threshold = 100, type = "ACTUAL" }
      forecast_100 = { threshold = 100, type = "FORECASTED" }
    }
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value.threshold
      threshold_type             = "PERCENTAGE"
      notification_type          = notification.value.type
      subscriber_email_addresses = [var.budget_alert_email]
      subscriber_sns_topic_arns  = notification.value.threshold == 100 ? [aws_sns_topic.reaper.arn] : []
    }
  }

  depends_on = [aws_sns_topic_policy.reaper, aws_sns_topic_subscription.reaper]
}
