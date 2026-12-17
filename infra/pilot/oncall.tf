# Read-only AI on-call responder (#208). The alert Lambda invokes it directly
# (ONCALL_FUNCTION) and appends the returned summary to the Telegram message.

variable "oncall_model_secret_arn" {
  type        = string
  default     = ""
  description = "Optional Secrets Manager ARN holding JSON {model_id, key, url?} for the on-call model. Empty returns a deterministic evidence summary."
}

data "archive_file" "oncall_lambda" {
  type        = "zip"
  source_file = "${path.module}/oncall_lambda/handler.py"
  output_path = "${path.module}/.terraform/oncall_lambda.zip"
}
resource "aws_cloudwatch_log_group" "oncall_lambda" {
  name              = "/aws/lambda/earsburning-prod-oncall"
  retention_in_days = 14
  tags              = { Issue = "208", Stage = "production" }
}
resource "aws_iam_role" "oncall_lambda" {
  name = "earsburning-prod-oncall"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Action = "sts:AssumeRole", Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }
  }] })
  tags = { Issue = "208", Stage = "production" }
}
# Read-only: no write verb on any resource except the responder's own log stream.
resource "aws_iam_role_policy" "oncall_lambda" {
  role = aws_iam_role.oncall_lambda.id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat([
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.oncall_lambda.arn}:*" },
    { Effect = "Allow", Action = ["logs:StartQuery", "logs:GetQueryResults", "logs:FilterLogEvents"], Resource = [aws_cloudwatch_log_group.app.arn, local.app_logs] },
    { Effect = "Allow", Action = ["xray:GetTraceSummaries", "xray:BatchGetTraces"], Resource = "*" },
    { Effect = "Allow", Action = ["cloudwatch:GetMetricData", "cloudwatch:DescribeAlarms"], Resource = "*" },
    { Effect = "Allow", Action = ["ecs:DescribeServices", "ecs:DescribeTaskDefinition"], Resource = "*" }
    ], var.oncall_model_secret_arn == "" ? [] : [
    { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = var.oncall_model_secret_arn }
  ]) })
}
resource "aws_lambda_function" "oncall" {
  function_name    = "earsburning-prod-oncall"
  role             = aws_iam_role.oncall_lambda.arn
  runtime          = "python3.12"
  handler          = "handler.handler"
  filename         = data.archive_file.oncall_lambda.output_path
  source_code_hash = data.archive_file.oncall_lambda.output_base64sha256
  timeout          = 19
  memory_size      = 256
  environment {
    variables = {
      ECS_CLUSTER             = aws_ecs_cluster.pilot.name
      ECS_SERVICE             = local.app_name
      LOG_GROUP               = aws_cloudwatch_log_group.app.name
      ONCALL_MODEL_SECRET_ARN = var.oncall_model_secret_arn
    }
  }
  depends_on = [aws_iam_role_policy.oncall_lambda, aws_cloudwatch_log_group.oncall_lambda]
  tags       = { Issue = "208", Stage = "production" }
}
# The alert Lambda may invoke only this function.
resource "aws_iam_role_policy" "alert_invokes_oncall" {
  role = aws_iam_role.alert_lambda.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = "lambda:InvokeFunction", Resource = aws_lambda_function.oncall.arn }
  ] })
}

output "oncall_function" { value = aws_lambda_function.oncall.function_name }
