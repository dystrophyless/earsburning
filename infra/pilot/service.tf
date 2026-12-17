resource "aws_ecs_cluster" "pilot" {
  name = local.name
}

resource "aws_service_discovery_private_dns_namespace" "pilot" {
  name = "pilot.earsburning.internal"
  vpc  = data.aws_vpc.default.id
}
resource "aws_service_discovery_service" "web" {
  name = "web"
  dns_config {
    namespace_id   = aws_service_discovery_private_dns_namespace.pilot.id
    routing_policy = "MULTIVALUE"
    dns_records {
      ttl  = 10
      type = "A"
    }
  }
}
locals {
  trust_ecs = jsonencode({ Version = "2012-10-17", Statement = [{
    Action    = "sts:AssumeRole", Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }
    Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
  }] })
  logging = {
    logDriver = "awslogs"
    options = {
      awslogs-group         = aws_cloudwatch_log_group.pilot.name
      awslogs-region        = "eu-central-1"
      awslogs-stream-prefix = "ecs"
    }
  }
}
resource "aws_iam_role" "exec" {
  name               = "${local.name}-exec"
  assume_role_policy = local.trust_ecs
}
resource "aws_iam_role_policy" "exec" {
  role = aws_iam_role.exec.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = local.logs },
    { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
    { Effect = "Allow", Action = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"], Resource = aws_ecr_repository.pilot.arn }
  ] })
}
resource "aws_iam_role" "task" {
  name               = "${local.name}-task"
  assume_role_policy = local.trust_ecs
}
resource "aws_iam_role_policy" "task" {
  role = aws_iam_role.task.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"], Resource = local.logs },
    { Effect = "Allow", Action = "dynamodb:GetItem", Resource = aws_dynamodb_table.pilot.arn,
    Condition = { "ForAllValues:StringEquals" = { "dynamodb:LeadingKeys" = ["invite", "health"] } } },
    { Effect = "Allow", Action = "dynamodb:PutItem", Resource = aws_dynamodb_table.pilot.arn,
    Condition = { "ForAllValues:StringEquals" = { "dynamodb:LeadingKeys" = ["suite-v2", "qa"] } } }
  ] })
}
variable "image_tag" {
  type        = string
  default     = "6f2a10b8ac15ff76cb2d9ee5fd373c4fd44b5cd204e5575496c35fc4615b32e0"
  description = "Immutable, successfully scanned ECR release from CodeBuild."
  validation {
    condition     = can(regex("^[a-f0-9]{64}$", var.image_tag))
    error_message = "Use the SHA-256 of the approved source archive."
  }
}
data "aws_ecr_image" "release" {
  repository_name = aws_ecr_repository.pilot.name
  image_tag       = var.image_tag
}
resource "aws_ecs_task_definition" "pilot" {
  family                   = local.name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.exec.arn
  task_role_arn            = aws_iam_role.task.arn
  container_definitions = jsonencode([
    {
      name                   = "web", essential = true
      image                  = "${aws_ecr_repository.pilot.repository_url}@${data.aws_ecr_image.release.image_digest}"
      cpu                    = 192, memory = 320
      readonlyRootFilesystem = true
      portMappings           = [{ containerPort = 8766, protocol = "tcp" }]
      environment = [
        { name = "TABLE", value = aws_dynamodb_table.pilot.name },
        { name = "PILOT_ORIGIN", value = "https://${local.domain}" }
      ]
      healthCheck = {
        command     = ["CMD", "python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8766/healthz', timeout=4)"]
        startPeriod = 40, interval = 30, timeout = 6, retries = 3
      }
      logConfiguration = local.logging
    },
    {
      name    = "adot", essential = true
      image   = "public.ecr.aws/aws-observability/aws-otel-collector:v0.51.0"
      cpu     = 64, memory = 192
      command = ["--config=env:AOT_CONFIG_CONTENT"]
      environment = [{ name = "AOT_CONFIG_CONTENT", value = yamlencode({
        receivers = { statsd = { endpoint = "127.0.0.1:8125", aggregation_interval = "60s" } }
        exporters = { awsemf = {
          namespace       = "EarsBurning/Pilot", log_group_name = aws_cloudwatch_log_group.pilot.name
          log_stream_name = "metrics", dimension_rollup_option = "NoDimensionRollup"
        } }
        service = { pipelines = { metrics = { receivers = ["statsd"], exporters = ["awsemf"] } } }
      }) }]
      logConfiguration = local.logging
    }
  ])
}

resource "aws_ecs_service" "pilot" {
  name                               = local.name
  cluster                            = aws_ecs_cluster.pilot.id
  task_definition                    = aws_ecs_task_definition.pilot.arn
  desired_count                      = 1
  launch_type                        = "FARGATE"
  health_check_grace_period_seconds  = 90
  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
  network_configuration {
    subnets          = local.subnets
    assign_public_ip = true
    security_groups  = [aws_security_group.web.id]
  }
  service_registries {
    registry_arn = aws_service_discovery_service.web.arn
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.web.arn
    container_name   = "web"
    container_port   = 8766
  }
  lifecycle { ignore_changes = [desired_count] }
  depends_on = [
    aws_lb_listener_rule.probe, aws_lb_listener_rule.web,
    aws_iam_role_policy.task, aws_iam_role_policy.exec, aws_vpc_security_group_egress_rule.apis
  ]
}
resource "aws_appautoscaling_target" "pilot" {
  min_capacity       = 1
  max_capacity       = 3
  resource_id        = "service/${aws_ecs_cluster.pilot.name}/${aws_ecs_service.pilot.name}"
  scalable_dimension = "ecs:service:DesiredCount"
  service_namespace  = "ecs"
}
resource "aws_appautoscaling_policy" "cpu" {
  name               = "${local.name}-cpu"
  policy_type        = "TargetTrackingScaling"
  resource_id        = aws_appautoscaling_target.pilot.resource_id
  scalable_dimension = aws_appautoscaling_target.pilot.scalable_dimension
  service_namespace  = aws_appautoscaling_target.pilot.service_namespace
  target_tracking_scaling_policy_configuration {
    predefined_metric_specification {
      predefined_metric_type = "ECSServiceAverageCPUUtilization"
    }
    target_value       = 60
    scale_in_cooldown  = 300
    scale_out_cooldown = 60
  }
}
