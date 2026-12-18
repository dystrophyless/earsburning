# Reddit collection through Monid in production (#187, #230). Enable with var.reddit_enabled
# after setting the secret value out of band; Terraform never holds it. See docs/infra/RUNBOOKS.md.

variable "reddit_enabled" {
  type        = bool
  default     = false
  description = "Collect Reddit through Monid in the worker. Set the earsburning/prod/monid-key value first."
}
variable "monid_daily_usd" {
  type        = number
  default     = 1
  description = "Daily Monid spending cap in US dollars across every instance (#230)."
  validation {
    condition     = var.monid_daily_usd >= 0 && var.monid_daily_usd <= 20
    error_message = "monid_daily_usd must be between 0 and 20."
  }
}

resource "aws_secretsmanager_secret" "monid" {
  name                    = "earsburning/prod/monid-key"
  description             = "Monid API key as a plain string."
  recovery_window_in_days = 7
  tags                    = local.app_tags
}

resource "aws_iam_role_policy" "app_reddit" {
  count = var.reddit_enabled ? 1 : 0
  name  = "reddit-secret"
  role  = aws_iam_role.app_task.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = "secretsmanager:GetSecretValue", Resource = aws_secretsmanager_secret.monid.arn }
  ] })
}

locals {
  reddit_environment = var.reddit_enabled ? [
    { name = "MONID_SECRET_ID", value = aws_secretsmanager_secret.monid.arn },
    { name = "MONID_DAILY_USD", value = tostring(var.monid_daily_usd) }
  ] : []
}
