mock_provider "aws" {
  override_during = plan

  mock_data "aws_availability_zones" {
    defaults = {
      names    = ["eu-central-1a", "eu-central-1b"]
      zone_ids = ["euc1-az1", "euc1-az2"]
    }
  }

  mock_resource "aws_ecr_repository" {
    defaults = {
      repository_url = "123456789012.dkr.ecr.eu-central-1.amazonaws.com/eb-loadtest/image"
      arn            = "arn:aws:ecr:eu-central-1:123456789012:repository/eb-loadtest/image"
    }
  }

  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:eb-loadtest/db-example" }
  }

  mock_resource "aws_db_instance" {
    defaults = { address = "example.eu-central-1.rds.amazonaws.com" }
  }

  mock_resource "aws_sqs_queue" {
    defaults = { url = "https://sqs.eu-central-1.amazonaws.com/123456789012/eb-loadtest" }
  }

  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:eu-central-1:123456789012:log-group:/eb-loadtest/test" }
  }

  mock_resource "aws_lb" {
    defaults = {
      dns_name   = "internal-eb-loadtest.eu-central-1.elb.amazonaws.com"
      arn        = "arn:aws:elasticloadbalancing:eu-central-1:123456789012:loadbalancer/app/eb-loadtest/0000000000000001"
      arn_suffix = "app/eb-loadtest/0000000000000001"
    }
  }

  mock_resource "aws_lb_target_group" {
    defaults = {
      arn        = "arn:aws:elasticloadbalancing:eu-central-1:123456789012:targetgroup/eb-loadtest/0000000000000002"
      arn_suffix = "targetgroup/eb-loadtest/0000000000000002"
    }
  }

  mock_resource "aws_acm_certificate" {
    defaults = { arn = "arn:aws:acm:eu-central-1:123456789012:certificate/00000000-0000-4000-8000-000000000000" }
  }

  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/eb-loadtest-test" }
  }

  mock_resource "aws_ecs_task_definition" {
    defaults = { arn = "arn:aws:ecs:eu-central-1:123456789012:task-definition/eb-loadtest-test:1" }
  }
}

mock_provider "tls" {}
mock_provider "archive" {}
mock_provider "random" {
  override_during = plan

  mock_resource "random_id" {
    defaults = { hex = "0011223344556677" }
  }
}
mock_provider "time" {}

variables {
  budget_alert_email = "ops@example.invalid"
}

run "compute_enabled" {
  command = plan
  variables {
    deploy_compute         = true
    app_digest             = "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    proxy_stand_digest     = "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    pgbouncer_stand_digest = "sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"
    seed_digest            = "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd"
    k6_digest              = "sha256:eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
    awscli_digest          = "sha256:ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
    adot_digest            = "sha256:0000000000000000000000000000000000000000000000000000000000000000"
    tuning_config          = "after"
    pool_max_client_conn   = 150
    pool_default_size      = 12
    pool_reserve_size      = 4
    pool_min_size          = 2
    app_min_tasks          = 2
    app_max_tasks          = 9
  }

  assert {
    condition = alltrue([
      for c in concat(jsondecode(aws_ecs_task_definition.app[0].container_definitions), flatten([
        for t in aws_ecs_task_definition.oneoff : jsondecode(t.container_definitions)
      ])) :
      contains(["app", "worker", "pgbouncer", "migrate", "seed", "indexes", "inventory"], c.name) ?
      jsonencode(try(c.secrets, [])) == jsonencode([{ name = "PGPASSWORD", valueFrom = aws_secretsmanager_secret.db.arn }]) :
      length(try(c.secrets, [])) == 0
    ])
    error_message = "Every database client must receive exactly the database secret."
  }

  assert {
    condition = alltrue([
      for c in flatten([
        jsondecode(aws_ecs_task_definition.app[0].container_definitions),
        [for t in aws_ecs_task_definition.oneoff : jsondecode(t.container_definitions)],
        [for t in aws_ecs_task_definition.generator : jsondecode(t.container_definitions)],
      ]) :
      can(regex("@sha256:[0-9a-f]{64}$", c.image)) && alltrue([
        for e in concat(try(c.environment, []), try(c.secrets, [])) :
        !can(regex("OPENROUTER|MONID|RESEND|EB_MODEL", upper(e.name)))
      ]) && !contains([for e in try(c.environment, []) : e.name], "PGPASSWORD")
    ])
    error_message = "Every image must be digest-pinned and settings must exclude plaintext passwords and third-party integrations."
  }

  assert {
    condition = alltrue(flatten([
      for t in aws_ecs_task_definition.generator : [
        for c in jsondecode(t.container_definitions) : length(try(c.secrets, [])) == 0
      ]
    ])) && !strcontains(aws_iam_role_policy.generator_exec[0].policy, "secretsmanager")
    error_message = "Generators must have neither database secret injection nor permission to read it."
  }

  assert {
    condition = alltrue([
      for c in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
      try({ for e in c.environment : e.name => e.value }["EB_DATABASE_URL"], "") ==
      "postgresql://discover@127.0.0.1:6432/discover?sslmode=disable" &&
      contains([for dependency in try(c.dependsOn, []) : "${dependency.containerName}:${dependency.condition}"], "pgbouncer:HEALTHY")
      if contains(["app", "worker"], c.name)
    ])
    error_message = "The app and worker must use local PgBouncer and wait for it to be healthy."
  }

  assert {
    condition = alltrue([
      for c in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
      jsonencode({ for e in c.environment : e.name => e.value if e.name != "DB_HOST" }) == jsonencode({
        POOL_MAX_CLIENT_CONN = tostring(var.pool_max_client_conn)
        POOL_DEFAULT_SIZE    = tostring(var.pool_default_size)
        POOL_RESERVE_SIZE    = tostring(var.pool_reserve_size)
        POOL_MIN_SIZE        = tostring(var.pool_min_size)
        EB_TUNING_CONFIG     = var.tuning_config
      }) && c.logConfiguration.options["awslogs-stream-prefix"] == "pgbouncer" && length(c.healthCheck.command) > 0
      if c.name == "pgbouncer"
    ]) && aws_ecs_task_definition.app[0].tags["TuningConfig"] == var.tuning_config
    error_message = "PgBouncer must expose the requested tuning, health check and evidence stream."
  }

  assert {
    condition = alltrue([
      for name, task in aws_ecs_task_definition.oneoff :
      jsonencode(jsondecode(task.container_definitions)[0].entryPoint) == jsonencode(["timeout", "--signal=TERM", "--kill-after=30s"]) &&
      jsonencode(jsondecode(task.container_definitions)[0].command) == jsonencode(concat(["3600", "python", "-B", "-m"], {
        migrate   = ["discover.migrate"]
        seed      = ["loadtest.stand.seed"]
        indexes   = ["loadtest.stand.seed", "--apply-indexes"]
        inventory = ["loadtest.stand.seed", "--inventory"]
      }[name])) &&
      !strcontains(join("", concat(jsondecode(task.container_definitions)[0].entryPoint, jsondecode(task.container_definitions)[0].command)), "$")
    ])
    error_message = "One-off task defaults must invoke the correct module and arguments directly through timeout."
  }

  assert {
    condition = alltrue(flatten([
      for t in aws_ecs_task_definition.generator : [
        for c in jsondecode(t.container_definitions) :
        jsonencode(c.entryPoint) == jsonencode(["sh", "-ec"]) && length(c.command) == 1 &&
        alltrue([for fragment in ["case", "MAX_SECONDS", "START_AT", "*[!0-9]*", "exit 64", "-ge 60", "-le 14400", "--kill-after=30s", "/work/exit_code"] :
          strcontains(c.command[0], fragment)
        ]) if c.name == "k6"
      ]
      ])) && alltrue(flatten([
      for t in aws_ecs_task_definition.generator : [
        for c in jsondecode(t.container_definitions) :
        jsonencode(c.dependsOn) == jsonencode([{ containerName = "k6", condition = "COMPLETE" }]) if c.name == "upload"
      ]
    ]))
    error_message = "The generator must validate timing, enforce the timeout and upload after k6 completes."
  }

  assert {
    condition = (
      aws_lb.app[0].internal && aws_lb_listener.https[0].protocol == "HTTPS" &&
      aws_lb_target_group.app[0].port == 8080 && one(aws_lb_target_group.app[0].health_check).path == "/healthz" &&
      one(aws_ecs_service.app[0].deployment_circuit_breaker).enable &&
      !one(aws_ecs_service.app[0].deployment_circuit_breaker).rollback &&
      aws_ecs_service.app[0].deployment_maximum_percent == 100 &&
      aws_appautoscaling_target.app[0].min_capacity == var.app_min_tasks &&
      aws_appautoscaling_target.app[0].max_capacity == var.app_max_tasks &&
      toset(keys(aws_appautoscaling_policy.app)) == toset(["cpu", "requests"]) &&
      contains([for c in jsondecode(aws_ecs_task_definition.app[0].container_definitions) : c.name], "adot") &&
      contains(aws_ecs_cluster_capacity_providers.stand[0].capacity_providers, "FARGATE_SPOT") &&
      one(aws_ecs_cluster_capacity_providers.stand[0].default_capacity_provider_strategy).capacity_provider == "FARGATE_SPOT" &&
      toset(keys(output.task_definitions)) == toset(["protocol", "browser", "migrate", "seed", "indexes", "inventory"]) &&
      output.dashboard == "eb-loadtest" &&
      alltrue([for group in aws_cloudwatch_log_group.compute : group.retention_in_days == 1])
    )
    error_message = "The service must expose private HTTPS, enforce scaling bounds and wire telemetry and Spot generators."
  }
}

run "compute_disabled" {
  command = plan

  assert {
    condition = (
      length(aws_ecs_task_definition.app) == 0 && length(aws_ecs_task_definition.oneoff) == 0 &&
      length(aws_ecs_task_definition.generator) == 0 && length(aws_ecs_service.app) == 0 &&
      length(aws_ecs_cluster_capacity_providers.stand) == 0 && length(aws_lb.app) == 0 &&
      length(aws_lb_listener.https) == 0 && length(aws_lb_target_group.app) == 0 &&
      length(tls_private_key.alb) == 0 && length(tls_self_signed_cert.alb) == 0 &&
      length(aws_acm_certificate.alb) == 0 && length(aws_iam_role.db_exec) == 0 &&
      length(aws_iam_role.app_task) == 0 && length(aws_iam_role.oneoff_task) == 0 &&
      length(aws_iam_role.generator_exec) == 0 && length(aws_iam_role.generator_task) == 0 &&
      length(aws_appautoscaling_target.app) == 0 && length(aws_appautoscaling_policy.app) == 0 &&
      length(aws_cloudwatch_log_group.compute) == 0 && length(aws_cloudwatch_log_group.container_insights) == 0 &&
      length(aws_cloudwatch_dashboard.stand) == 0 && output.cluster == "eb-loadtest" &&
      output.service == null && output.alb_url == null && output.dashboard == null && output.task_definitions == null
    )
    error_message = "Foundation mode must keep the cluster and omit phase-three compute."
  }
}
