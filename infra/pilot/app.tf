# earsburning app (sign-in, onboarding, feed, API) on earsburning.app with PostgreSQL (#189).
# The landing stays on the pilot service; ingress.tf sends every other path here.

variable "app_release" {
  type        = string
  default     = ""
  description = "Tag suffix of the scanned app-<tag>, proxy-<tag> and pgbouncer-<tag> images. Empty disables the app service."
  validation {
    condition     = var.app_release == "" || can(regex("^[a-f0-9]{12,64}$", var.app_release))
    error_message = "Use the hexadecimal release tag pushed to the app repository."
  }
}
variable "trust_proxy_client_ip" {
  type        = bool
  default     = true
  nullable    = false
  description = "Set false to disable per-client signup limiting when the app image enables it. True leaves the image's behavior in effect."
}
variable "db_password" {
  type        = string
  ephemeral   = true
  sensitive   = true
  nullable    = true
  default     = null
  description = "Database password, written only when RDS and Secrets Manager are created. Supply through TF_VAR_db_password with db_password_version."
  validation {
    condition     = var.db_password == null || var.db_password_version != null
    error_message = "Set db_password_version together with db_password."
  }
}
variable "db_password_version" {
  type        = number
  default     = null
  description = "Write-only version paired with db_password at creation. Leave unset for deploys; changes are ignored afterwards."
}
variable "resend_secret_arn" {
  type        = string
  default     = ""
  description = "Secrets Manager ARN holding the Resend API key. Empty disables email codes."
}
variable "mail_from" {
  type    = string
  default = "earsburning <noreply@earsburning.app>"
}
variable "model_secret_arn" {
  type        = string
  default     = ""
  description = "Secrets Manager ARN holding the OpenRouter API key for AI profile and reply drafts (#218). Empty disables them."
}
variable "model_id" {
  type        = string
  default     = "deepseek/deepseek-v4.1-flash-1214"
  description = "OpenRouter model for AI profile and reply drafts (#218)."
}

variable "fit_check" {
  type        = bool
  default     = false
  description = "Run the Discover fit check (#224) in the web app and the queue worker with the drafts OpenRouter key (#226). Needs model_secret_arn and model_id."
  validation {
    condition     = !var.fit_check || (var.model_secret_arn != "" && var.model_id != "")
    error_message = "fit_check needs model_secret_arn and model_id: the fit check uses the drafts OpenRouter key."
  }
}

variable "suppress_model_drafts" {
  type        = bool
  default     = false
  description = "Disable web profile and reply drafts while retaining the execution role's model secret grant."
  validation {
    condition     = !var.suppress_model_drafts || (var.model_secret_arn != "" && var.model_id != "" && !var.fit_check)
    error_message = "Draft suppression requires a model secret ARN, a model ID and the fit check turned off."
  }
}

locals {
  app_name   = "earsburning-app"
  app_on     = var.app_release != ""
  app_tags   = { Issue = "189", Stage = "production" }
  verify     = var.resend_secret_arn != ""
  model      = var.model_secret_arn != "" && var.model_id != ""
  model_web  = local.model && !var.suppress_model_drafts
  fit        = var.fit_check && local.model
  app_logs   = "${aws_cloudwatch_log_group.app.arn}:*"
  app_secret = compact([aws_secretsmanager_secret.db.arn, var.resend_secret_arn, local.model ? var.model_secret_arn : ""])
  app_image  = local.app_on ? "${aws_ecr_repository.app.repository_url}@${data.aws_ecr_image.app[0].image_digest}" : null
  app_logging = {
    logDriver = "awslogs"
    options = {
      awslogs-group         = aws_cloudwatch_log_group.app.name
      awslogs-region        = "eu-central-1"
      awslogs-stream-prefix = "ecs"
    }
  }
}

resource "aws_ecr_repository" "app" {
  name                 = local.app_name
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
  tags = local.app_tags
}
resource "aws_cloudwatch_log_group" "app" {
  name              = "/earsburning/app"
  retention_in_days = 14
  tags              = local.app_tags
}

# Network: ALB -> proxy 8080; app -> database 5432 and public HTTPS sources.
resource "aws_security_group" "app" {
  name   = "${local.app_name}-web"
  vpc_id = data.aws_vpc.default.id
  tags   = local.app_tags
}
resource "aws_security_group" "db" {
  name   = "${local.app_name}-db"
  vpc_id = data.aws_vpc.default.id
  tags   = local.app_tags
}
resource "aws_vpc_security_group_ingress_rule" "app_proxy" {
  security_group_id            = aws_security_group.app.id
  referenced_security_group_id = aws_security_group.alb.id
  ip_protocol                  = "tcp"
  from_port                    = 8080
  to_port                      = 8080
}
resource "aws_vpc_security_group_egress_rule" "app_https" {
  security_group_id = aws_security_group.app.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}
resource "aws_vpc_security_group_egress_rule" "app_db" {
  security_group_id            = aws_security_group.app.id
  referenced_security_group_id = aws_security_group.db.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}
resource "aws_vpc_security_group_ingress_rule" "db_app" {
  security_group_id            = aws_security_group.db.id
  referenced_security_group_id = aws_security_group.app.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}

# Database: private, encrypted, backed up; the password never enters state or deploys.
resource "aws_secretsmanager_secret" "db" {
  name                    = "${local.app_name}-db"
  recovery_window_in_days = 7
  tags                    = local.app_tags
}
resource "aws_secretsmanager_secret_version" "db" {
  secret_id                = aws_secretsmanager_secret.db.id
  secret_string_wo         = var.db_password
  secret_string_wo_version = var.db_password_version
  # Deploys run without the password. Rotation is an operator step, see docs/infra/pilot.md.
  lifecycle {
    ignore_changes = [secret_string_wo_version]
  }
}
resource "aws_db_subnet_group" "app" {
  name       = local.app_name
  subnet_ids = local.subnets
  tags       = local.app_tags
}
resource "aws_db_instance" "app" {
  identifier                 = local.app_name
  engine                     = "postgres"
  engine_version             = "17"
  instance_class             = "db.t4g.micro"
  allocated_storage          = 20
  storage_type               = "gp3"
  storage_encrypted          = true
  db_name                    = "discover"
  username                   = "discover"
  password_wo                = var.db_password
  password_wo_version        = var.db_password_version
  db_subnet_group_name       = aws_db_subnet_group.app.name
  vpc_security_group_ids     = [aws_security_group.db.id]
  publicly_accessible        = false
  multi_az                   = false
  backup_retention_period    = var.db_backup_retention_days
  backup_window              = "20:00-20:30"
  copy_tags_to_snapshot      = true
  deletion_protection        = true
  skip_final_snapshot        = false
  final_snapshot_identifier  = "${local.app_name}-final"
  auto_minor_version_upgrade = true
  ca_cert_identifier         = "rds-ca-rsa2048-g1"
  tags                       = local.app_tags
  lifecycle {
    ignore_changes = [password_wo_version]
  }
}

# Execution role: pull images, write logs, read the database and optional secrets. The task role is in observability.tf.
resource "aws_iam_role" "app_exec" {
  name               = "${local.app_name}-exec"
  assume_role_policy = local.trust_ecs
  tags               = local.app_tags
}
resource "aws_iam_role_policy" "app_exec" {
  role = aws_iam_role.app_exec.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = local.app_logs },
    { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
    { Effect = "Allow", Action = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"], Resource = aws_ecr_repository.app.arn },
    { Effect = "Allow", Action = "secretsmanager:GetSecretValue", Resource = local.app_secret }
  ] })
}

data "aws_ecr_image" "app" {
  count           = local.app_on ? 1 : 0
  repository_name = aws_ecr_repository.app.name
  image_tag       = "app-${var.app_release}"
}
data "aws_ecr_image" "proxy" {
  count           = local.app_on ? 1 : 0
  repository_name = aws_ecr_repository.app.name
  image_tag       = "proxy-${var.app_release}"
}

resource "aws_lb_target_group" "app" {
  name                 = local.app_name
  port                 = 8080
  protocol             = "HTTP"
  target_type          = "ip"
  deregistration_delay = 15
  vpc_id               = data.aws_vpc.default.id
  health_check {
    path                = "/healthz"
    interval            = 15
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
  tags = local.app_tags
}

locals {
  app_web_container = {
    name                   = "app", essential = true
    image                  = local.app_image
    cpu                    = 112, memoryReservation = 224
    readonlyRootFilesystem = true
    command                = concat(["--sources", local.collection_sources], local.verify ? ["--verify-email"] : [], local.fit ? ["--fit-check"] : [])
    environment = concat(
      local.app_data_environment,
      local.app_otel_env, # observability.tf (#195)
      local.verify ? [{ name = "EB_MAIL_FROM", value = var.mail_from }] : [],
      local.model_web ? [{ name = "EB_MODEL_ID", value = var.model_id }] : [],
      var.trust_proxy_client_ip ? [] : [{ name = "EB_TRUST_PROXY_CLIENT_IP", value = "0" }]
    )
    secrets = concat(
      [local.app_db_secret],
      local.verify ? [{ name = "RESEND_API_KEY", valueFrom = var.resend_secret_arn }] : [],
      local.model_web ? [{ name = "OPENROUTER_API_KEY", valueFrom = var.model_secret_arn }] : []
    )
    dependsOn = local.app_pool_ready
    healthCheck = {
      command     = ["CMD", "python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8767/healthz', timeout=4)"]
      startPeriod = 40, interval = 30, timeout = 6, retries = 3
    }
    logConfiguration = local.app_logging
  }
}

resource "aws_ecs_task_definition" "app" {
  count                    = local.app_on ? 1 : 0
  family                   = local.app_name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "256"
  memory                   = "1024" # 512 for app and proxy, the rest for the ADOT sidecar (#195)
  execution_role_arn       = aws_iam_role.app_exec.arn
  task_role_arn            = aws_iam_role.app_task.arn # observability.tf (#195)
  volume { name = "pgbouncer-tmp" }
  volume { name = "proxy-tmp" }
  container_definitions = jsonencode([
    local.app_web_container,
    {
      # Fargate mounts the empty volume as root. Only this one-shot chown runs as root.
      name                   = "proxy-init", essential = false
      image                  = "${aws_ecr_repository.app.repository_url}@${data.aws_ecr_image.proxy[0].image_digest}"
      user                   = "0"
      readonlyRootFilesystem = true
      entryPoint             = ["/bin/chown"]
      command                = ["101:101", "/tmp"]
      mountPoints            = [{ sourceVolume = "proxy-tmp", containerPath = "/tmp" }]
      logConfiguration       = local.app_logging
    },
    {
      name                   = "proxy", essential = true
      image                  = "${aws_ecr_repository.app.repository_url}@${data.aws_ecr_image.proxy[0].image_digest}"
      cpu                    = 32, memoryReservation = 40
      readonlyRootFilesystem = true
      portMappings           = [{ containerPort = 8080, protocol = "tcp" }]
      mountPoints            = [{ sourceVolume = "proxy-tmp", containerPath = "/tmp" }]
      dependsOn = [
        { containerName = "app", condition = "START" },
        { containerName = "proxy-init", condition = "SUCCESS" }
      ]
      logConfiguration = local.app_logging
    },
    local.app_pool_container,
    local.app_worker_container,
    local.app_adot, # observability.tf (#195)
  ])
  tags = local.app_tags
}

resource "aws_ecs_service" "app" {
  count                              = local.app_on ? 1 : 0
  name                               = local.app_name
  cluster                            = aws_ecs_cluster.pilot.id
  task_definition                    = aws_ecs_task_definition.app[0].arn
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
    security_groups  = [aws_security_group.app.id]
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.app.arn
    container_name   = "proxy"
    container_port   = 8080
  }
  service_registries {
    registry_arn = aws_service_discovery_service.app.arn # app_scaling.tf (#215)
  }
  lifecycle { ignore_changes = [desired_count] } # autoscaling owns the count (#215)
  depends_on = [
    aws_lb_listener_rule.web, aws_iam_role_policy.app_exec, aws_iam_role_policy.app_queue,
    aws_vpc_security_group_egress_rule.app_https, aws_vpc_security_group_egress_rule.app_db
  ]
  tags = merge(local.app_tags, { Release = var.app_release })
}

output "app_repository" { value = aws_ecr_repository.app.repository_url }
# Read the service tag so a migration-only apply cannot record a new service release.
output "app_release" { value = try(aws_ecs_service.app[0].tags["Release"], "") }
output "db_endpoint" { value = aws_db_instance.app.address }
