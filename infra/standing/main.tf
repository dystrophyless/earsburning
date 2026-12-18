locals {
  name    = "earsburning-dev"
  host    = "dev.earsburning.app"
  pilot   = "earsburning-pilot"
  region  = "eu-central-1"
  account = data.aws_caller_identity.current.account_id
  issuer  = "token.actions.githubusercontent.com"
}
variable "alert_email" {
  type      = string
  sensitive = true
}
# Enabling Threads or X is configuration only: change this list and apply. Same image.
variable "sources" {
  type    = string
  default = "hn"
}
variable "monid_daily_usd" {
  description = "Daily Monid spending cap in US dollars for Reddit collection (#230)."
  type        = number
  default     = 1
  validation {
    condition     = var.monid_daily_usd >= 0 && var.monid_daily_usd <= 20
    error_message = "monid_daily_usd must be between 0 and 20."
  }
}
variable "x_daily_cap" {
  type    = number
  default = 200
}
variable "model_id" {
  type        = string
  default     = "deepseek/deepseek-v4.1-flash-1214"
  description = "OpenRouter model for AI profile and reply drafts (#218)."
}
data "aws_caller_identity" "current" {}
data "aws_lb" "pilot" { name = local.pilot }
data "aws_lb_listener" "https" {
  load_balancer_arn = data.aws_lb.pilot.arn
  port              = 443
}
data "aws_route53_zone" "public" {
  name         = "earsburning.app"
  private_zone = false
}
resource "aws_ecs_cluster" "dev" { name = local.name }
resource "aws_acm_certificate" "dev" {
  domain_name       = local.host
  validation_method = "DNS"
  lifecycle { create_before_destroy = true }
}
resource "aws_route53_record" "validation" {
  zone_id = data.aws_route53_zone.public.zone_id
  name    = one(aws_acm_certificate.dev.domain_validation_options).resource_record_name
  type    = "CNAME"
  ttl     = 60
  records = [one(aws_acm_certificate.dev.domain_validation_options).resource_record_value]
}
resource "aws_acm_certificate_validation" "dev" {
  certificate_arn         = aws_acm_certificate.dev.arn
  validation_record_fqdns = [aws_route53_record.validation.fqdn]
}
resource "aws_lb_listener_certificate" "dev" {
  listener_arn    = data.aws_lb_listener.https.arn
  certificate_arn = aws_acm_certificate_validation.dev.certificate_arn
}
resource "aws_security_group" "dev" {
  name   = local.name
  vpc_id = data.aws_lb.pilot.vpc_id
}
resource "aws_vpc_security_group_egress_rule" "forward" {
  security_group_id            = one(data.aws_lb.pilot.security_groups)
  referenced_security_group_id = aws_security_group.dev.id
  ip_protocol                  = "tcp"
  from_port                    = 8080
  to_port                      = 8080
}
resource "aws_vpc_security_group_ingress_rule" "alb" {
  security_group_id            = aws_security_group.dev.id
  referenced_security_group_id = one(data.aws_lb.pilot.security_groups)
  ip_protocol                  = "tcp"
  from_port                    = 8080
  to_port                      = 8080
}
resource "aws_vpc_security_group_egress_rule" "https" {
  security_group_id = aws_security_group.dev.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}
resource "aws_lb_target_group" "dev" {
  name                 = local.name
  vpc_id               = data.aws_lb.pilot.vpc_id
  port                 = 8080
  protocol             = "HTTP"
  target_type          = "ip"
  deregistration_delay = 10
  health_check {
    path                = "/healthz"
    interval            = 15
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
}
resource "aws_lb_listener_rule" "dev" {
  listener_arn = data.aws_lb_listener.https.arn
  priority     = 164
  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.dev.arn
  }
  condition {
    host_header { values = [local.host] }
  }
}
resource "aws_route53_record" "dev" {
  depends_on = [aws_lb_listener_rule.dev, aws_lb_listener_certificate.dev]
  zone_id    = data.aws_route53_zone.public.zone_id
  name       = local.host
  type       = "A"
  alias {
    name                   = data.aws_lb.pilot.dns_name
    zone_id                = data.aws_lb.pilot.zone_id
    evaluate_target_health = false
  }
}
resource "aws_ecr_repository" "dev" {
  name = local.name
  image_scanning_configuration { scan_on_push = true }
}
resource "aws_ecr_lifecycle_policy" "dev" {
  repository = aws_ecr_repository.dev.name
  policy     = jsonencode({ rules = [{ rulePriority = 1, selection = { tagStatus = "untagged", countType = "sinceImagePushed", countUnit = "days", countNumber = 7 }, action = { type = "expire" } }] })
}
resource "aws_cloudwatch_log_group" "dev" {
  name              = "/earsburning/dev"
  retention_in_days = 7
}
resource "aws_iam_role" "exec" {
  name               = "${local.name}-exec"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ecs-tasks.amazonaws.com" } }] })
}
resource "aws_iam_role_policy" "exec" {
  name = "pull-dev"
  role = aws_iam_role.exec.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
    { Effect = "Allow", Action = ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"], Resource = aws_ecr_repository.dev.arn },
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.dev.arn}:*" }
  ] })
}
# Values are set out of band (see docs/agents/DEV_CONTRACT.md); Terraform never holds them.
resource "aws_secretsmanager_secret" "threads" {
  name = "earsburning/dev/threads-token"
}
resource "aws_secretsmanager_secret" "x" {
  name = "earsburning/dev/x-bearer"
}
# OpenRouter API key for AI profile and reply drafts (#218). Read at runtime, so DEV starts without a value.
resource "aws_secretsmanager_secret" "openrouter" {
  name = "earsburning/dev/openrouter-key"
}
# Monid API key for Reddit collection (#230). Read at runtime; without a value Reddit reports reason "key".
resource "aws_secretsmanager_secret" "monid" {
  name = "earsburning/dev/monid-key"
}
resource "aws_iam_role" "task" {
  name               = "${local.name}-task"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ecs-tasks.amazonaws.com" } }] })
}
resource "aws_iam_role_policy" "task" {
  name = "social-secrets"
  role = aws_iam_role.task.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = "secretsmanager:GetSecretValue", Resource = [aws_secretsmanager_secret.threads.arn, aws_secretsmanager_secret.x.arn, aws_secretsmanager_secret.openrouter.arn, aws_secretsmanager_secret.monid.arn] },
    { Effect = "Allow", Action = "secretsmanager:PutSecretValue", Resource = aws_secretsmanager_secret.threads.arn }
  ] })
}
resource "aws_sns_topic" "alarms" { name = "${local.name}-alarms" }
resource "aws_sns_topic_subscription" "alarms" {
  topic_arn = aws_sns_topic.alarms.arn
  protocol  = "email"
  endpoint  = var.alert_email
}
# One metric filter and alarm per structured event in discover/events.py ALARMED.
locals {
  alarmed = ["threads_token_renewal_failed", "threads_credential_rejected", "x_credential_rejected", "x_daily_cap_reached", "source_secret_missing"]
}
resource "aws_cloudwatch_log_metric_filter" "event" {
  for_each       = toset(local.alarmed)
  name           = "${local.name}-${each.key}"
  log_group_name = aws_cloudwatch_log_group.dev.name
  pattern        = "{ $.eb_event = \"${each.key}\" }"
  metric_transformation {
    name      = each.key
    namespace = "earsburning/dev"
    value     = "1"
  }
}
resource "aws_cloudwatch_metric_alarm" "event" {
  for_each            = toset(local.alarmed)
  alarm_name          = "${local.name}-${each.key}"
  namespace           = "earsburning/dev"
  metric_name         = each.key
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
}
resource "aws_ecs_task_definition" "dev" {
  family                   = local.name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.exec.arn
  task_role_arn            = aws_iam_role.task.arn
  container_definitions = jsonencode([for name in ["web", "proxy"] : {
    name         = name, essential = true, image = "${aws_ecr_repository.dev.repository_url}:${name}",
    portMappings = name == "proxy" ? [{ containerPort = 8080, protocol = "tcp" }] : [],
    environment = name == "web" ? [
      { name = "EB_SOURCES", value = var.sources },
      { name = "EB_X_DAILY_CAP", value = tostring(var.x_daily_cap) },
      { name = "AWS_REGION", value = local.region },
      { name = "THREADS_TOKEN_SECRET_ID", value = aws_secretsmanager_secret.threads.arn },
      { name = "X_BEARER_SECRET_ID", value = aws_secretsmanager_secret.x.arn },
      { name = "OPENROUTER_SECRET_ID", value = aws_secretsmanager_secret.openrouter.arn },
      { name = "MONID_SECRET_ID", value = aws_secretsmanager_secret.monid.arn },
      { name = "MONID_DAILY_USD", value = tostring(var.monid_daily_usd) },
      { name = "EB_MODEL_ID", value = var.model_id }
    ] : [],
    logConfiguration = { logDriver = "awslogs", options = {
      awslogs-group = aws_cloudwatch_log_group.dev.name, awslogs-region = local.region, awslogs-stream-prefix = "dev"
    } }
  }])
}
resource "aws_ecs_service" "dev" {
  depends_on      = [aws_lb_listener_rule.dev, aws_iam_role_policy.exec, aws_vpc_security_group_egress_rule.forward]
  cluster         = aws_ecs_cluster.dev.arn
  name            = local.name
  task_definition = aws_ecs_task_definition.dev.arn
  desired_count   = 0
  propagate_tags  = "SERVICE"
  lifecycle { ignore_changes = [desired_count] }
  launch_type                        = "FARGATE"
  health_check_grace_period_seconds  = 60
  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
  network_configuration {
    subnets          = data.aws_lb.pilot.subnets
    assign_public_ip = true
    security_groups  = [aws_security_group.dev.id]
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.dev.arn
    container_name   = "proxy"
    container_port   = 8080
  }
}
resource "aws_iam_role" "release" {
  name = "${local.name}-release"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect    = "Allow", Action = "sts:AssumeRoleWithWebIdentity",
    Principal = { Federated = "arn:aws:iam::${local.account}:oidc-provider/${local.issuer}" },
    Condition = { StringEquals = {
      "${local.issuer}:aud" = "sts.amazonaws.com",
      "${local.issuer}:sub" = "repo:dystrophyless@211993896/earsburning@1495246269:ref:refs/heads/main"
    } }
  }] })
}
resource "aws_iam_role_policy" "release" {
  role = aws_iam_role.release.id
  name = "deploy-dev"
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
    { Effect = "Allow", Action = ["ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage", "ecr:DescribeImages", "ecr:BatchCheckLayerAvailability", "ecr:PutImage", "ecr:InitiateLayerUpload", "ecr:UploadLayerPart", "ecr:CompleteLayerUpload"], Resource = aws_ecr_repository.dev.arn },
    { Effect = "Allow", Action = ["ecs:UpdateService", "ecs:DescribeServices"], Resource = aws_ecs_service.dev.id },
    { Effect = "Allow", Action = "ecs:ListTasks", Resource = "*", Condition = { ArnEquals = { "ecs:cluster" = aws_ecs_cluster.dev.arn } } },
    { Effect = "Allow", Action = "ecs:DescribeTasks", Resource = "arn:aws:ecs:eu-central-1:${local.account}:task/earsburning-dev/*" },
    { Effect = "Allow", Action = ["ssm:GetParameter", "ssm:PutParameter"], Resource = aws_ssm_parameter.verified.arn }
  ] })
}
resource "aws_budgets_budget" "dev" {
  name         = local.name
  budget_type  = "COST"
  limit_amount = "25"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"
  cost_filter {
    name   = "TagKeyValue"
    values = ["Stage$dev"]
  }
  dynamic "notification" {
    for_each = [80, 100]
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [var.alert_email]
    }
  }
}
resource "aws_ce_cost_allocation_tag" "stage" {
  tag_key = "Stage"
  status  = "Active"
  lifecycle { prevent_destroy = true }
}

resource "aws_ssm_parameter" "verified" {
  name  = "/earsburning/dev/verified"
  type  = "String"
  value = "{}"
  lifecycle { ignore_changes = [value] }
}
