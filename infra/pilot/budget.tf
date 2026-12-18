variable "production_budget_email" {
  description = "Private notification address. Leave empty to defer budget creation."
  type        = string
  default     = ""
}

variable "production_budget_usd" {
  type    = number
  default = 30
  validation {
    condition     = var.production_budget_usd > 0
    error_message = "Monthly budget must be positive."
  }
}

resource "aws_budgets_budget" "production" {
  count        = trimspace(var.production_budget_email) == "" ? 0 : 1
  name         = "earsburning-production"
  budget_type  = "COST"
  limit_amount = tostring(var.production_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"
  cost_filter {
    name   = "TagKeyValue"
    values = ["Stage$production"]
  }
  dynamic "notification" {
    for_each = [80, 100]
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [trimspace(var.production_budget_email)]
    }
  }
}
