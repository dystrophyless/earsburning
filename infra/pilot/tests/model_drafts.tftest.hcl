mock_provider "aws" {}
mock_provider "aws" { alias = "us_east_1" }

mock_provider "archive" {}

variables {
  app_release  = "0123456789ab"
  enable_https = false
  # The mocked RDS and Secrets Manager schemas require a write-only value at creation.
  db_password         = join("-", ["terraform", "mock", "only"])
  db_password_version = 1
}

override_data {
  target          = data.aws_subnets.available
  override_during = plan
  values = {
    ids = ["subnet-00000000000000001", "subnet-00000000000000002"]
  }
}

# The same image digests must be resolved at every step of a same-release recovery.
override_data {
  target          = data.aws_ecr_image.app[0]
  override_during = plan
  values = {
    image_digest = "sha256:1111111111111111111111111111111111111111111111111111111111111111"
  }
}

override_data {
  target          = data.aws_ecr_image.proxy[0]
  override_during = plan
  values = {
    image_digest = "sha256:2222222222222222222222222222222222222222222222222222222222222222"
  }
}

override_data {
  target          = data.aws_ecr_image.pgbouncer[0]
  override_during = plan
  values = {
    image_digest = "sha256:3333333333333333333333333333333333333333333333333333333333333333"
  }
}

override_resource {
  target = aws_iam_role.app_exec
  values = {
    arn = "arn:aws:iam::123456789012:role/test-app-exec"
  }
}

override_resource {
  target = aws_iam_role.app_task
  values = {
    arn = "arn:aws:iam::123456789012:role/test-app-task"
  }
}

# Materialize certificate validation record keys before planning the service.
override_resource {
  target = aws_acm_certificate.pilot
  values = {
    domain_validation_options = []
  }
}

override_resource {
  target = aws_acm_certificate.hosts
  values = {
    domain_validation_options = []
  }
}

# Valid ARN fixtures for dependencies validated by the service and ingress schemas.
override_resource {
  target = aws_lb.pilot
  values = {
    arn = "arn:aws:elasticloadbalancing:eu-central-1:123456789012:loadbalancer/app/test-pilot/0123456789abcdef"
  }
}

override_resource {
  target = aws_lb_target_group.app
  values = {
    arn = "arn:aws:elasticloadbalancing:eu-central-1:123456789012:targetgroup/test-app/0123456789abcdef"
  }
}

override_resource {
  target = aws_lb_target_group.web
  values = {
    arn = "arn:aws:elasticloadbalancing:eu-central-1:123456789012:targetgroup/test-web/0123456789abcdef"
  }
}

override_resource {
  target = aws_service_discovery_service.app
  values = {
    arn = "arn:aws:servicediscovery:eu-central-1:123456789012:service/srv-0123456789abcdef"
  }
}

run "prepare_certificate_state" {
  command = apply

  plan_options {
    target = [aws_acm_certificate.pilot, aws_acm_certificate.hosts]
  }
}

run "without_model_configuration" {
  command = apply

  plan_options {
    target = [aws_ecs_service.app, aws_ecs_task_definition.app_migrate]
  }

  assert {
    condition     = !local.model && !local.model_web && !local.fit
    error_message = "The model, web draft and fit-check flags must match this configuration."
  }

  assert {
    condition = (
      one([
        for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
        { for entry in container.environment : entry.name => entry.value } if container.name == "app"
      ]) == { for entry in concat(local.app_data_environment, local.app_otel_env) : entry.name => entry.value } &&
      one([
        for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
        { for entry in container.secrets : entry.name => entry.valueFrom } if container.name == "app"
      ]) == { PGPASSWORD = aws_secretsmanager_secret.db.arn }
    )
    error_message = "The web environment and secret references must differ only by the model settings."
  }
}

# Share state across the three transitions. The mock provider does not model ECS task immutability.
# Request replacement on each toggle so Terraform generates a new task ARN for the real service reference.
run "enabled" {
  command = apply

  plan_options {
    target = [aws_ecs_service.app, aws_ecs_task_definition.app_migrate]
  }

  variables {
    model_secret_arn = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:test-drafts-abcdef"
  }

  assert {
    condition     = local.model && local.model_web && !local.fit
    error_message = "The model, web draft and fit-check flags must match this configuration."
  }

  assert {
    condition = (
      one([
        for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
        { for entry in container.environment : entry.name => entry.value } if container.name == "app"
      ]) == { for entry in concat(local.app_data_environment, local.app_otel_env, [{ name = "EB_MODEL_ID", value = var.model_id }]) : entry.name => entry.value } &&
      one([
        for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
        { for entry in container.secrets : entry.name => entry.valueFrom } if container.name == "app"
      ]) == { PGPASSWORD = aws_secretsmanager_secret.db.arn, OPENROUTER_API_KEY = var.model_secret_arn }
    )
    error_message = "The web environment and secret references must differ only by the model settings."
  }

  assert {
    condition = (
      aws_iam_role_policy.app_exec.role == aws_iam_role.app_exec.id &&
      one([
        for statement in jsondecode(aws_iam_role_policy.app_exec.policy).Statement :
        statement if contains(flatten([statement.Action]), "secretsmanager:GetSecretValue")
        ]) == {
        Effect   = "Allow"
        Action   = "secretsmanager:GetSecretValue"
        Resource = [aws_secretsmanager_secret.db.arn, var.model_secret_arn]
      }
    )
    error_message = "The execution role must retain the exact database and model secret grant."
  }

  assert {
    condition = toset([
      for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) : container.name
      ]) == toset(["adot", "app", "pgbouncer", "proxy", "proxy-init", "worker"]) && alltrue([
      for container in concat(
        jsondecode(aws_ecs_task_definition.app[0].container_definitions),
        jsondecode(aws_ecs_task_definition.app_migrate[0].container_definitions),
        ) : (
        !try(contains(container.command, "--fit-check"), false) &&
        (container.name == "app" || (
          !contains(try([for entry in container.secrets : entry.name], []), "OPENROUTER_API_KEY") &&
          !contains(try([for entry in container.environment : entry.name], []), "EB_MODEL_ID")
        ))
      )
    ])
    error_message = "The fit check must stay off and only the web container may receive model settings."
  }

  assert {
    condition = (
      aws_ecs_service.app[0].task_definition == aws_ecs_task_definition.app[0].arn &&
      output.app_service_task_arn == aws_ecs_service.app[0].task_definition &&
      output.app_migration_task_arn == aws_ecs_task_definition.app_migrate[0].arn &&
      output.app_service_task_arn != "" &&
      output.app_migration_task_arn != ""
    )
    error_message = "The service must reference the web task ARN, and both task ARNs must be set."
  }
}

run "suppressed" {
  command = apply

  plan_options {
    target  = [aws_ecs_service.app, aws_ecs_task_definition.app_migrate]
    replace = [aws_ecs_task_definition.app[0]]
  }

  variables {
    model_secret_arn      = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:test-drafts-abcdef"
    suppress_model_drafts = true
  }

  assert {
    condition     = local.model && !local.model_web && !local.fit
    error_message = "The model, web draft and fit-check flags must match this configuration."
  }

  assert {
    condition = (
      one([
        for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
        { for entry in container.environment : entry.name => entry.value } if container.name == "app"
      ]) == { for entry in concat(local.app_data_environment, local.app_otel_env) : entry.name => entry.value } &&
      one([
        for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
        { for entry in container.secrets : entry.name => entry.valueFrom } if container.name == "app"
      ]) == { PGPASSWORD = aws_secretsmanager_secret.db.arn }
    )
    error_message = "The web environment and secret references must differ only by the model settings."
  }

  assert {
    condition = (
      aws_iam_role_policy.app_exec.role == aws_iam_role.app_exec.id &&
      one([
        for statement in jsondecode(aws_iam_role_policy.app_exec.policy).Statement :
        statement if contains(flatten([statement.Action]), "secretsmanager:GetSecretValue")
        ]) == {
        Effect   = "Allow"
        Action   = "secretsmanager:GetSecretValue"
        Resource = [aws_secretsmanager_secret.db.arn, var.model_secret_arn]
      }
    )
    error_message = "The execution role must retain the exact database and model secret grant."
  }

  assert {
    condition = toset([
      for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) : container.name
      ]) == toset(["adot", "app", "pgbouncer", "proxy", "proxy-init", "worker"]) && alltrue([
      for container in concat(
        jsondecode(aws_ecs_task_definition.app[0].container_definitions),
        jsondecode(aws_ecs_task_definition.app_migrate[0].container_definitions),
        ) : (
        !try(contains(container.command, "--fit-check"), false) &&
        (container.name == "app" || (
          !contains(try([for entry in container.secrets : entry.name], []), "OPENROUTER_API_KEY") &&
          !contains(try([for entry in container.environment : entry.name], []), "EB_MODEL_ID")
        ))
      )
    ])
    error_message = "The fit check must stay off and only the web container may receive model settings."
  }

  assert {
    condition = (
      aws_ecs_service.app[0].task_definition == aws_ecs_task_definition.app[0].arn &&
      output.app_service_task_arn == aws_ecs_service.app[0].task_definition &&
      output.app_migration_task_arn == aws_ecs_task_definition.app_migrate[0].arn &&
      output.app_service_task_arn != run.enabled.app_service_task_arn &&
      output.app_migration_task_arn == run.enabled.app_migration_task_arn
    )
    error_message = "The service must reference the changed web task ARN while the migration ARN stays fixed."
  }
}

run "reenabled" {
  command = apply

  plan_options {
    target  = [aws_ecs_service.app, aws_ecs_task_definition.app_migrate]
    replace = [aws_ecs_task_definition.app[0]]
  }

  variables {
    model_secret_arn = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:test-drafts-abcdef"
  }

  assert {
    condition     = local.model && local.model_web && !local.fit
    error_message = "The model, web draft and fit-check flags must match this configuration."
  }

  assert {
    condition = (
      one([
        for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
        { for entry in container.environment : entry.name => entry.value } if container.name == "app"
      ]) == { for entry in concat(local.app_data_environment, local.app_otel_env, [{ name = "EB_MODEL_ID", value = var.model_id }]) : entry.name => entry.value } &&
      one([
        for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
        { for entry in container.secrets : entry.name => entry.valueFrom } if container.name == "app"
      ]) == { PGPASSWORD = aws_secretsmanager_secret.db.arn, OPENROUTER_API_KEY = var.model_secret_arn }
    )
    error_message = "The web environment and secret references must differ only by the model settings."
  }

  assert {
    condition = (
      aws_iam_role_policy.app_exec.role == aws_iam_role.app_exec.id &&
      one([
        for statement in jsondecode(aws_iam_role_policy.app_exec.policy).Statement :
        statement if contains(flatten([statement.Action]), "secretsmanager:GetSecretValue")
        ]) == {
        Effect   = "Allow"
        Action   = "secretsmanager:GetSecretValue"
        Resource = [aws_secretsmanager_secret.db.arn, var.model_secret_arn]
      }
    )
    error_message = "The execution role must retain the exact database and model secret grant."
  }

  assert {
    condition = toset([
      for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) : container.name
      ]) == toset(["adot", "app", "pgbouncer", "proxy", "proxy-init", "worker"]) && alltrue([
      for container in concat(
        jsondecode(aws_ecs_task_definition.app[0].container_definitions),
        jsondecode(aws_ecs_task_definition.app_migrate[0].container_definitions),
        ) : (
        !try(contains(container.command, "--fit-check"), false) &&
        (container.name == "app" || (
          !contains(try([for entry in container.secrets : entry.name], []), "OPENROUTER_API_KEY") &&
          !contains(try([for entry in container.environment : entry.name], []), "EB_MODEL_ID")
        ))
      )
    ])
    error_message = "The fit check must stay off and only the web container may receive model settings."
  }

  assert {
    condition = (
      aws_ecs_service.app[0].task_definition == aws_ecs_task_definition.app[0].arn &&
      output.app_service_task_arn == aws_ecs_service.app[0].task_definition &&
      output.app_migration_task_arn == aws_ecs_task_definition.app_migrate[0].arn &&
      output.app_service_task_arn != run.suppressed.app_service_task_arn &&
      output.app_migration_task_arn == run.enabled.app_migration_task_arn
    )
    error_message = "The service must reference the changed web task ARN while the migration ARN stays fixed."
  }
}

run "suppressed_without_arn" {
  command = plan

  plan_options {
    target = [aws_ecs_task_definition.app]
  }

  variables {
    suppress_model_drafts = true
  }

  expect_failures = [var.suppress_model_drafts]
}

run "suppressed_without_model_id" {
  command = plan

  plan_options {
    target = [aws_ecs_task_definition.app]
  }

  variables {
    suppress_model_drafts = true
    model_secret_arn      = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:test-drafts-abcdef"
    model_id              = ""
  }

  expect_failures = [var.suppress_model_drafts]
}

run "suppressed_with_fit_check" {
  command = plan

  plan_options {
    target = [aws_ecs_task_definition.app]
  }

  variables {
    suppress_model_drafts = true
    model_secret_arn      = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:test-drafts-abcdef"
    fit_check             = true
  }

  expect_failures = [var.suppress_model_drafts]
}
