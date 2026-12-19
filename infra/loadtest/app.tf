locals {
  app_service_name = "eb-loadtest-app"
  ecs_trust = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ecs-tasks.amazonaws.com" } }]
  })
  db_secret  = [{ name = "PGPASSWORD", valueFrom = local.db_secret_arn }]
  db_host    = { name = "DB_HOST", value = local.db_address }
  pool_ready = [{ containerName = "pgbouncer", condition = "HEALTHY" }]
  app_environment = [
    { name = "EB_DATABASE_URL", value = "postgresql://discover@127.0.0.1:6432/discover?sslmode=disable" },
    { name = "EB_MANAGED_SCHEMA", value = "1" },
    { name = "QUEUE_URL", value = local.queue_url },
    { name = "OTEL_EXPORTER_OTLP_ENDPOINT", value = "http://127.0.0.1:4318" },
    { name = "EB_STATSD", value = "127.0.0.1:8125" },
  ]
  app_image        = var.deploy_compute ? "${local.repo.app}@${var.app_digest}" : null
  proxy_image      = var.deploy_compute ? "${local.repo["proxy-stand"]}@${var.proxy_stand_digest}" : null
  ecr_pull_actions = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"]
  ecs_log_actions  = ["logs:CreateLogStream", "logs:PutLogEvents"]
}

resource "aws_ecs_cluster" "stand" {
  name = "eb-loadtest"

  setting {
    name  = "containerInsights"
    value = "enhanced"
  }
}

resource "aws_ecs_cluster_capacity_providers" "stand" {
  count              = var.deploy_compute ? 1 : 0
  cluster_name       = aws_ecs_cluster.stand.name
  capacity_providers = ["FARGATE", "FARGATE_SPOT"]

  default_capacity_provider_strategy {
    capacity_provider = "FARGATE_SPOT"
    weight            = 1
  }
}

resource "aws_iam_role" "db_exec" {
  count              = var.deploy_compute ? 1 : 0
  name               = "eb-loadtest-db-exec"
  assume_role_policy = local.ecs_trust
}

resource "aws_iam_role_policy" "db_exec" {
  count = var.deploy_compute ? 1 : 0
  role  = aws_iam_role.db_exec[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = local.ecs_log_actions, Resource = [for key in ["app", "oneoff"] : "${aws_cloudwatch_log_group.compute[key].arn}:*"] },
      { Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = "*" },
      { Effect = "Allow", Action = local.ecr_pull_actions, Resource = [
        for key in ["app", "proxy-stand", "pgbouncer-stand", "seed", "adot"] : aws_ecr_repository.stand[key].arn
      ] },
      { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = local.db_secret_arn },
    ]
  })
}

resource "aws_iam_role" "app_task" {
  count              = var.deploy_compute ? 1 : 0
  name               = "eb-loadtest-app-task"
  assume_role_policy = local.ecs_trust
}

resource "aws_iam_role_policy" "app_task" {
  count = var.deploy_compute ? 1 : 0
  role  = aws_iam_role.app_task[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["xray:PutTraceSegments", "xray:PutTelemetryRecords", "xray:GetSamplingRules", "xray:GetSamplingTargets"], Resource = "*" },
      { Effect = "Allow", Action = concat(local.ecs_log_actions, ["logs:DescribeLogStreams"]), Resource = [
        aws_cloudwatch_log_group.compute["app"].arn, "${aws_cloudwatch_log_group.compute["app"].arn}:*"
      ] },
      { Effect = "Allow", Action = ["sqs:SendMessage", "sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:ChangeMessageVisibility"], Resource = local.queue_arn },
    ]
  })
}

resource "aws_ecs_task_definition" "app" {
  count                    = var.deploy_compute ? 1 : 0
  family                   = local.app_service_name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = tostring(var.app_task_cpu)
  memory                   = tostring(var.app_task_memory)
  execution_role_arn       = aws_iam_role.db_exec[0].arn
  task_role_arn            = aws_iam_role.app_task[0].arn

  volume { name = "pgbouncer-tmp" }
  volume { name = "proxy-tmp" }

  container_definitions = jsonencode([
    {
      name                   = "app"
      essential              = true
      image                  = local.app_image
      cpu                    = var.app_cpu
      memoryReservation      = var.app_memory
      readonlyRootFilesystem = true
      command                = ["--sources", "hn"]
      environment            = local.app_environment
      secrets                = local.db_secret
      dependsOn              = local.pool_ready
      healthCheck = {
        command     = ["CMD", "python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8767/healthz', timeout=4)"]
        startPeriod = 40
        interval    = 30
        timeout     = 6
        retries     = 3
      }
      logConfiguration = local.compute_logging.app
    },
    {
      name                   = "worker"
      essential              = true
      image                  = local.app_image
      cpu                    = var.worker_cpu
      memoryReservation      = var.worker_memory
      readonlyRootFilesystem = true
      entryPoint             = ["python", "-B"]
      command                = ["-m", "discover.worker"]
      environment            = concat(local.app_environment, [{ name = "EB_COLLECTION_SOURCES", value = "hn" }])
      secrets                = local.db_secret
      dependsOn              = local.pool_ready
      logConfiguration       = local.compute_logging.app
    },
    {
      name                   = "pgbouncer"
      essential              = true
      image                  = "${local.repo["pgbouncer-stand"]}@${var.pgbouncer_stand_digest}"
      cpu                    = var.pgbouncer_cpu
      memoryReservation      = var.pgbouncer_memory
      readonlyRootFilesystem = true
      environment = concat([local.db_host], [
        { name = "POOL_MAX_CLIENT_CONN", value = tostring(var.pool_max_client_conn) },
        { name = "POOL_DEFAULT_SIZE", value = tostring(var.pool_default_size) },
        { name = "POOL_RESERVE_SIZE", value = tostring(var.pool_reserve_size) },
        { name = "POOL_MIN_SIZE", value = tostring(var.pool_min_size) },
        { name = "EB_TUNING_CONFIG", value = var.tuning_config },
      ])
      secrets     = local.db_secret
      mountPoints = [{ sourceVolume = "pgbouncer-tmp", containerPath = "/run/pgbouncer" }]
      healthCheck = {
        command     = ["CMD", "python", "-c", "import socket; socket.create_connection(('127.0.0.1', 6432), 2).close()"]
        startPeriod = 10
        interval    = 10
        timeout     = 3
        retries     = 3
      }
      logConfiguration = merge(local.compute_logging.app, {
        options = merge(local.compute_logging.app.options, { awslogs-stream-prefix = "pgbouncer" })
      })
    },
    {
      name                   = "proxy-init"
      essential              = false
      image                  = local.proxy_image
      user                   = "0"
      readonlyRootFilesystem = true
      entryPoint             = ["/bin/chown"]
      command                = ["101:101", "/tmp"]
      mountPoints            = [{ sourceVolume = "proxy-tmp", containerPath = "/tmp" }]
      logConfiguration       = local.compute_logging.app
    },
    {
      name                   = "proxy"
      essential              = true
      image                  = local.proxy_image
      cpu                    = var.proxy_cpu
      memoryReservation      = var.proxy_memory
      readonlyRootFilesystem = true
      portMappings           = [{ containerPort = 8080, protocol = "tcp" }]
      mountPoints            = [{ sourceVolume = "proxy-tmp", containerPath = "/tmp" }]
      dependsOn = [
        { containerName = "app", condition = "START" },
        { containerName = "proxy-init", condition = "SUCCESS" },
      ]
      logConfiguration = local.compute_logging.app
    },
    local.app_adot,
  ])

  depends_on = [aws_iam_role_policy.db_exec, aws_iam_role_policy.app_task, aws_secretsmanager_secret_version.db]
  tags       = { TuningConfig = var.tuning_config }
}

resource "aws_lb" "app" {
  count              = var.deploy_compute ? 1 : 0
  name               = "eb-loadtest"
  internal           = true
  load_balancer_type = "application"
  subnets            = local.subnets
  security_groups    = [local.sg.alb]
}

resource "tls_private_key" "alb" {
  count     = var.deploy_compute ? 1 : 0
  algorithm = "RSA"
  rsa_bits  = 2048
}

resource "tls_self_signed_cert" "alb" {
  count                 = var.deploy_compute ? 1 : 0
  private_key_pem       = tls_private_key.alb[0].private_key_pem
  dns_names             = [aws_lb.app[0].dns_name]
  validity_period_hours = 168
  allowed_uses          = ["digital_signature", "key_encipherment", "server_auth"]

  subject {
    common_name = aws_lb.app[0].dns_name
  }
}

resource "aws_acm_certificate" "alb" {
  count            = var.deploy_compute ? 1 : 0
  private_key      = tls_private_key.alb[0].private_key_pem
  certificate_body = tls_self_signed_cert.alb[0].cert_pem
}

resource "aws_lb_target_group" "app" {
  count                = var.deploy_compute ? 1 : 0
  name                 = "eb-loadtest"
  vpc_id               = aws_vpc.stand.id
  target_type          = "ip"
  protocol             = "HTTP"
  port                 = 8080
  deregistration_delay = 15

  health_check {
    path                = "/healthz"
    interval            = 15
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
}

resource "aws_lb_listener" "https" {
  count             = var.deploy_compute ? 1 : 0
  load_balancer_arn = aws_lb.app[0].arn
  port              = 443
  protocol          = "HTTPS"
  certificate_arn   = aws_acm_certificate.alb[0].arn
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app[0].arn
  }
}

resource "aws_ecs_service" "app" {
  count                             = var.deploy_compute ? 1 : 0
  name                              = local.app_service_name
  cluster                           = aws_ecs_cluster.stand.id
  task_definition                   = aws_ecs_task_definition.app[0].arn
  desired_count                     = var.app_min_tasks
  launch_type                       = "FARGATE"
  health_check_grace_period_seconds = 90
  # Stop-first deployment keeps the replica ceiling in force even at maximum capacity.
  deployment_minimum_healthy_percent = 0
  deployment_maximum_percent         = 100
  propagate_tags                     = "TASK_DEFINITION"

  deployment_circuit_breaker {
    enable   = true
    rollback = false
  }

  network_configuration {
    subnets          = local.subnets
    assign_public_ip = false
    security_groups  = [local.sg.app]
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.app[0].arn
    container_name   = "proxy"
    container_port   = 8080
  }

  lifecycle { ignore_changes = [desired_count] }

  depends_on = [
    aws_lb_listener.https, aws_cloudwatch_log_group.container_insights,
    aws_vpc_endpoint.interface, aws_vpc_endpoint.s3,
    aws_vpc_security_group_ingress_rule.stand, aws_vpc_security_group_egress_rule.stand,
    aws_vpc_security_group_egress_rule.s3, aws_route53_resolver_firewall_rule_group_association.stand,
  ]
}

resource "aws_appautoscaling_target" "app" {
  count              = var.deploy_compute ? 1 : 0
  min_capacity       = var.app_min_tasks
  max_capacity       = var.app_max_tasks
  resource_id        = "service/${aws_ecs_cluster.stand.name}/${aws_ecs_service.app[0].name}"
  scalable_dimension = "ecs:service:DesiredCount"
  service_namespace  = "ecs"
}

resource "aws_appautoscaling_policy" "app" {
  for_each = var.deploy_compute ? {
    cpu      = { metric = "ECSServiceAverageCPUUtilization", target = 60, resource_label = null }
    requests = { metric = "ALBRequestCountPerTarget", target = 1000, resource_label = "${aws_lb.app[0].arn_suffix}/${aws_lb_target_group.app[0].arn_suffix}" }
  } : {}

  name               = "${local.app_service_name}-${each.key}"
  policy_type        = "TargetTrackingScaling"
  resource_id        = aws_appautoscaling_target.app[0].resource_id
  scalable_dimension = aws_appautoscaling_target.app[0].scalable_dimension
  service_namespace  = aws_appautoscaling_target.app[0].service_namespace

  target_tracking_scaling_policy_configuration {
    predefined_metric_specification {
      predefined_metric_type = each.value.metric
      resource_label         = each.value.resource_label
    }
    target_value       = each.value.target
    scale_in_cooldown  = 300
    scale_out_cooldown = 60
  }
}
