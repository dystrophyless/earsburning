variable "db_backup_retention_days" {
  type        = number
  default     = 1
  description = "Days of automated RDS backups. The AWS free plan allows at most 1; raise to 7 after an account plan upgrade (#236)."
}

variable "social_sources" {
  type        = string
  default     = ""
  description = "Threads and X sources to collect in production: \"\", \"threads\", \"x\" or \"threads,x\" (#212). Set the secret values first."
  validation {
    condition     = contains(["", "threads", "x", "threads,x"], var.social_sources)
    error_message = "Use \"\", \"threads\", \"x\" or \"threads,x\"."
  }
}
variable "x_daily_cap" {
  type        = number
  default     = 200
  description = "Billed X Post reads per UTC day across every instance (about $0.005 each)."
}

locals {
  social_on          = var.social_sources != ""
  collection_sources = join(",", compact(["hn,stackexchange,lemmy", var.reddit_enabled ? "reddit" : "", var.social_sources]))
  # Secret IDs only; the service reads the values at runtime with the task role (social.tf).
  region_environment = local.social_on || var.reddit_enabled ? [{ name = "AWS_REGION", value = "eu-central-1" }] : []
  social_environment = local.social_on ? [
    { name = "THREADS_TOKEN_SECRET_ID", value = aws_secretsmanager_secret.threads.arn },
    { name = "X_BEARER_SECRET_ID", value = aws_secretsmanager_secret.x.arn },
    { name = "EB_X_DAILY_CAP", value = tostring(var.x_daily_cap) }
  ] : []
  app_db_secret     = { name = "PGPASSWORD", valueFrom = aws_secretsmanager_secret.db.arn }
  app_direct_db_url = "postgresql://discover@${aws_db_instance.app.address}:5432/discover?sslmode=verify-full&sslrootcert=/etc/ssl/rds-ca.pem"
  app_data_environment = concat([
    { name = "EB_DATABASE_URL", value = "postgresql://discover@127.0.0.1:6432/discover?sslmode=disable" },
    { name = "EB_MANAGED_SCHEMA", value = "1" },
    { name = "QUEUE_URL", value = aws_sqs_queue.collection.url },
  ], local.region_environment, local.social_environment, local.reddit_environment)
  app_pool_ready = [{ containerName = "pgbouncer", condition = "HEALTHY" }]
  app_pool_container = {
    name                   = "pgbouncer", essential = true
    image                  = local.app_on ? "${aws_ecr_repository.app.repository_url}@${data.aws_ecr_image.pgbouncer[0].image_digest}" : null
    cpu                    = 32, memoryReservation = 40
    readonlyRootFilesystem = true
    environment            = [{ name = "DB_HOST", value = aws_db_instance.app.address }]
    secrets                = [local.app_db_secret]
    mountPoints            = [{ sourceVolume = "pgbouncer-tmp", containerPath = "/run/pgbouncer" }]
    healthCheck = {
      command     = ["CMD", "python", "-c", "import socket; socket.create_connection(('127.0.0.1', 6432), 2).close()"]
      startPeriod = 10, interval = 10, timeout = 3, retries = 3
    }
    logConfiguration = local.app_logging
  }
  app_worker_container = {
    name                   = "worker", essential = true
    image                  = local.app_image
    cpu                    = 80, memoryReservation = 128
    readonlyRootFilesystem = true
    entryPoint             = ["python", "-B"]
    command                = ["-m", "discover.worker"]
    environment = concat(local.app_data_environment, [
      { name = "EB_COLLECTION_SOURCES", value = local.collection_sources }
    ])
    secrets          = [local.app_db_secret]
    dependsOn        = local.app_pool_ready
    logConfiguration = local.app_logging
  }
}

data "aws_ecr_image" "pgbouncer" {
  count           = local.app_on ? 1 : 0
  repository_name = aws_ecr_repository.app.name
  image_tag       = "pgbouncer-${var.app_release}"
}

resource "aws_sqs_queue" "collection_dlq" {
  name                      = "${local.app_name}-collection-dlq"
  message_retention_seconds = 1209600
  sqs_managed_sse_enabled   = true
  tags                      = local.app_tags
}

resource "aws_sqs_queue" "collection" {
  name                       = "${local.app_name}-collection"
  message_retention_seconds  = 345600
  receive_wait_time_seconds  = 20
  visibility_timeout_seconds = 900
  sqs_managed_sse_enabled    = true
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.collection_dlq.arn
    maxReceiveCount     = 5
  })
  tags = local.app_tags
}

resource "aws_sqs_queue_redrive_allow_policy" "collection" {
  queue_url = aws_sqs_queue.collection_dlq.url
  redrive_allow_policy = jsonencode({
    redrivePermission = "byQueue"
    sourceQueueArns   = [aws_sqs_queue.collection.arn]
  })
}

# The app task role (observability.tf) also carries queue access for the producer and the worker.
resource "aws_iam_role_policy" "app_queue" {
  role = aws_iam_role.app_task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["sqs:SendMessage", "sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:ChangeMessageVisibility"]
      Resource = aws_sqs_queue.collection.arn
    }]
  })
}

resource "aws_ecs_task_definition" "app_migrate" {
  count                    = local.app_on ? 1 : 0
  family                   = "${local.app_name}-migrate"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.app_exec.arn
  container_definitions = jsonencode([{
    name                   = "migrate", essential = true
    image                  = local.app_image
    readonlyRootFilesystem = true
    entryPoint             = ["python", "-B"]
    command                = ["-m", "discover.migrate"]
    environment            = [{ name = "EB_DATABASE_URL", value = local.app_direct_db_url }]
    secrets                = [local.app_db_secret]
    logConfiguration       = local.app_logging
  }])
  depends_on = [
    aws_iam_role_policy.app_exec, aws_vpc_security_group_egress_rule.app_https,
    aws_vpc_security_group_egress_rule.app_db, aws_vpc_security_group_ingress_rule.db_app
  ]
  tags = local.app_tags
}

output "app_task_network" {
  value = {
    awsvpcConfiguration = {
      subnets        = local.subnets
      securityGroups = [aws_security_group.app.id]
      assignPublicIp = "ENABLED"
    }
  }
}

output "app_migration_task_arn" {
  value = one(aws_ecs_task_definition.app_migrate[*].arn)
}

output "app_service_task_arn" {
  value = one(aws_ecs_task_definition.app[*].arn)
}
