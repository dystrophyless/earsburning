mock_provider "aws" {}
mock_provider "aws" { alias = "us_east_1" }

mock_provider "archive" {}

variables {
  app_release  = "0123456789ab"
  enable_https = false
  # The mocked RDS and Secrets Manager schemas require a write-only value at creation.
  db_password         = join("-", ["terraform", "mock", "only"])
  db_password_version = 1
  model_secret_arn    = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:test-drafts-abcdef"
}

override_data {
  target          = data.aws_subnets.available
  override_during = plan
  values = {
    ids = ["subnet-00000000000000001", "subnet-00000000000000002"]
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


# Terraform evaluates the Route 53 for_each keys when tearing down the test state.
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

run "off_is_unchanged" {
  command = apply

  # Exercise the app and migrate tasks and the execution policy with their dependencies.
  plan_options {
    target = [
      aws_ecs_task_definition.app,
      aws_ecs_task_definition.app_migrate,
      aws_iam_role_policy.app_exec,
      aws_acm_certificate.pilot,
      aws_acm_certificate.hosts,
    ]
  }

  assert {
    condition = one([
      for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
      container.command if container.name == "app"
    ]) == ["--sources", "hn,stackexchange,lemmy"]
    error_message = "With fit_check off, the web command must match the existing sources command."
  }

  assert {
    condition = one([
      for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
      container.command if container.name == "worker"
    ]) == ["-m", "discover.worker"]
    error_message = "With fit_check off, the worker command must match the existing module command."
  }

  assert {
    condition = one([
      for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
      container.secrets if container.name == "worker"
    ]) == [{ name = "PGPASSWORD", valueFrom = aws_secretsmanager_secret.db.arn }]
    error_message = "With fit_check off, the worker must have exactly the database secret reference."
  }

  assert {
    condition = alltrue([
      for container in concat(
        jsondecode(aws_ecs_task_definition.app[0].container_definitions),
        jsondecode(aws_ecs_task_definition.app_migrate[0].container_definitions),
      ) : !try(contains(container.command, "--fit-check"), false)
    ])
    error_message = "With fit_check off, no app or migrate container may have --fit-check."
  }

  # Check the same web fixtures in both runs so a regression in both
  # configurations cannot pass by making the two runs equally wrong.
  assert {
    condition = one([
      for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
      { for entry in container.environment : entry.name => entry.value } if container.name == "app"
      ]) == {
      EB_DATABASE_URL             = "postgresql://discover@127.0.0.1:6432/discover?sslmode=disable"
      EB_MANAGED_SCHEMA           = "1"
      QUEUE_URL                   = aws_sqs_queue.collection.url
      OTEL_EXPORTER_OTLP_ENDPOINT = "http://127.0.0.1:4318"
      EB_STATSD                   = "127.0.0.1:8125"
      EB_MODEL_ID                 = var.model_id
    }
    error_message = "With fit_check off, the web environment must match the existing drafts-enabled environment."
  }

  assert {
    condition = one([
      for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
      { for entry in container.secrets : entry.name => entry.valueFrom } if container.name == "app"
      ]) == {
      PGPASSWORD         = aws_secretsmanager_secret.db.arn
      OPENROUTER_API_KEY = var.model_secret_arn
    }
    error_message = "With fit_check off, the web container must reference only the database and drafts secrets."
  }

  assert {
    condition = sort(flatten([
      for statement in jsondecode(aws_iam_role_policy.app_exec.policy).Statement :
      statement.Resource if contains(flatten([statement.Action]), "secretsmanager:GetSecretValue")
    ])) == sort([aws_secretsmanager_secret.db.arn, var.model_secret_arn])
    error_message = "With fit_check off, the execution policy must grant GetSecretValue for exactly the database and drafts ARNs."
  }
}

run "on_with_drafts_key" {
  command = apply

  # Exercise the app and migrate tasks and the execution policy with their dependencies.
  plan_options {
    target = [
      aws_ecs_task_definition.app,
      aws_ecs_task_definition.app_migrate,
      aws_iam_role_policy.app_exec,
      aws_acm_certificate.pilot,
      aws_acm_certificate.hosts,
    ]
  }

  variables {
    fit_check = true
  }

  assert {
    condition = alltrue([
      for name in ["app", "worker"] : try(element(reverse(one([
        for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
        container.command if container.name == name
      ])), 0) == "--fit-check", false)
    ])
    error_message = "With fit_check on, both web and worker commands must end with --fit-check."
  }

  assert {
    condition = one([
      for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
      [for entry in container.secrets : entry.valueFrom if entry.name == "OPENROUTER_API_KEY"] if container.name == "worker"
    ]) == [var.model_secret_arn]
    error_message = "The worker must have exactly one OPENROUTER_API_KEY reference, pointing to the drafts ARN."
  }

  assert {
    condition = one([
      for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
      { for entry in container.environment : entry.name => entry.value } if container.name == "app"
      ]) == {
      EB_DATABASE_URL             = "postgresql://discover@127.0.0.1:6432/discover?sslmode=disable"
      EB_MANAGED_SCHEMA           = "1"
      QUEUE_URL                   = aws_sqs_queue.collection.url
      OTEL_EXPORTER_OTLP_ENDPOINT = "http://127.0.0.1:4318"
      EB_STATSD                   = "127.0.0.1:8125"
      EB_MODEL_ID                 = var.model_id
    }
    error_message = "Enabling fit_check must preserve the web environment asserted in off_is_unchanged."
  }

  assert {
    condition = one([
      for container in jsondecode(aws_ecs_task_definition.app[0].container_definitions) :
      { for entry in container.secrets : entry.name => entry.valueFrom } if container.name == "app"
      ]) == {
      PGPASSWORD         = aws_secretsmanager_secret.db.arn
      OPENROUTER_API_KEY = var.model_secret_arn
    }
    error_message = "Enabling fit_check must preserve the web secret references asserted in off_is_unchanged."
  }

  assert {
    condition = sort([
      for container in concat(
        jsondecode(aws_ecs_task_definition.app[0].container_definitions),
        jsondecode(aws_ecs_task_definition.app_migrate[0].container_definitions),
      ) : container.name if !contains(["app", "worker"], container.name)
    ]) == sort(["adot", "migrate", "pgbouncer", "proxy", "proxy-init"])
    error_message = "The app and migrate task definitions must contain all five non-fit-check containers."
  }

  assert {
    condition = alltrue([
      for container in concat(
        jsondecode(aws_ecs_task_definition.app[0].container_definitions),
        jsondecode(aws_ecs_task_definition.app_migrate[0].container_definitions),
        ) : (
        !try(contains(container.command, "--fit-check"), false) &&
        !contains(try([for entry in container.secrets : entry.name], []), "OPENROUTER_API_KEY")
      ) if !contains(["app", "worker"], container.name)
    ])
    error_message = "Only web and worker may receive --fit-check or the OPENROUTER_API_KEY reference."
  }

  assert {
    condition = alltrue(flatten([
      for container in concat(
        jsondecode(aws_ecs_task_definition.app[0].container_definitions),
        jsondecode(aws_ecs_task_definition.app_migrate[0].container_definitions),
        ) : [
        for name in try([for entry in container.environment : entry.name], []) :
        !contains(["OPENROUTER_API_KEY", "EB_SCORER"], name)
      ]
    ]))
    error_message = "No app or migrate container may set OPENROUTER_API_KEY or EB_SCORER in its plain environment."
  }

  assert {
    condition = sort(flatten([
      for statement in jsondecode(aws_iam_role_policy.app_exec.policy).Statement :
      statement.Resource if contains(flatten([statement.Action]), "secretsmanager:GetSecretValue")
    ])) == sort([aws_secretsmanager_secret.db.arn, var.model_secret_arn])
    error_message = "Enabling fit_check must preserve the GetSecretValue resources asserted in off_is_unchanged."
  }
}

run "on_without_drafts_key" {
  command = plan

  # Exercise the app and migrate tasks and the execution policy with their dependencies.
  plan_options {
    target = [
      aws_ecs_task_definition.app,
      aws_ecs_task_definition.app_migrate,
      aws_iam_role_policy.app_exec,
    ]
  }

  variables {
    fit_check        = true
    model_secret_arn = ""
  }

  expect_failures = [var.fit_check]
}

run "on_without_model_id" {
  command = plan

  # Exercise the app and migrate tasks and the execution policy with their dependencies.
  plan_options {
    target = [
      aws_ecs_task_definition.app,
      aws_ecs_task_definition.app_migrate,
      aws_iam_role_policy.app_exec,
    ]
  }

  variables {
    fit_check = true
    model_id  = ""
  }

  expect_failures = [var.fit_check]
}
