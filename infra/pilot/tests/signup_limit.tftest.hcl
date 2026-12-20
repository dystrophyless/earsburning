mock_provider "aws" {}
mock_provider "aws" { alias = "us_east_1" }

mock_provider "archive" {}

variables {
  app_release         = "0123456789ab"
  enable_https        = false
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

override_resource {
  target          = aws_iam_role.app_exec
  override_during = plan
  values = {
    arn = "arn:aws:iam::123456789012:role/test-app-exec"
  }
}

override_resource {
  target          = aws_iam_role.app_task
  override_during = plan
  values = {
    arn = "arn:aws:iam::123456789012:role/test-app-task"
  }
}

override_resource {
  target          = aws_lb.pilot
  override_during = plan
  values = {
    arn = "arn:aws:elasticloadbalancing:eu-central-1:123456789012:loadbalancer/app/test-pilot/0123456789abcdef"
  }
}

override_resource {
  target          = aws_sqs_queue.collection_dlq
  override_during = plan
  values = {
    arn = "arn:aws:sqs:eu-central-1:123456789012:test-collection-dlq"
  }
}

override_resource {
  target          = aws_sqs_queue.collection
  override_during = plan
  values = {
    url = "https://sqs.eu-central-1.amazonaws.com/123456789012/test-collection"
  }
}

run "load_balancer_appends_client_address" {
  command = plan

  plan_options {
    target = [aws_lb.pilot]
  }

  assert {
    condition = (
      aws_lb.pilot.xff_header_processing_mode == "append" &&
      can(regex("(?m)^\\s*xff_header_processing_mode\\s*=\\s*\"append\"\\s*$", file("${path.module}/ingress.tf")))
    )
    error_message = "The application load balancer must explicitly set X-Forwarded-For processing to append."
  }
}

# The task's JSON is unknown during a fresh plan while ECR lookups are deferred.
# Check the web container object that Terraform passes to jsonencode.
run "default_leaves_app_startup_unchanged" {
  command = plan

  plan_options {
    target = [aws_ecs_task_definition.app]
  }

  assert {
    condition     = tolist(local.app_web_container.command) == tolist(["--sources", "hn,stackexchange,lemmy"])
    error_message = "By default, Terraform must pass exactly the existing sources command to the app."
  }

  assert {
    condition = { for entry in local.app_web_container.environment : entry.name => entry.value } == {
      EB_DATABASE_URL             = "postgresql://discover@127.0.0.1:6432/discover?sslmode=disable"
      EB_MANAGED_SCHEMA           = "1"
      QUEUE_URL                   = "https://sqs.eu-central-1.amazonaws.com/123456789012/test-collection"
      OTEL_EXPORTER_OTLP_ENDPOINT = "http://127.0.0.1:4318"
      EB_STATSD                   = "127.0.0.1:8125"
    }
    error_message = "By default, the app environment must match the existing production settings."
  }

  assert {
    condition     = !contains(keys(local.app_web_container), "entryPoint")
    error_message = "Terraform must leave the app image in control of its entrypoint."
  }

  # ECR's data sources can be deferred until the repository has been created.
  assert {
    condition = alltrue([
      for name in ["app", "proxy"] : can(regex(
        "(?s)data\\s+\"aws_ecr_image\"\\s+\"${name}\"\\s*\\{[^}]*image_tag\\s*=\\s*\"${name}-\\$\\{var\\.app_release\\}\"",
        file("${path.module}/app.tf"),
      ))
    ])
    error_message = "The app and proxy image lookups must both use var.app_release."
  }
}

run "false_only_adds_disable_setting" {
  command = plan

  plan_options {
    target = [aws_ecs_task_definition.app]
  }

  variables {
    trust_proxy_client_ip = false
  }

  assert {
    condition     = tolist(local.app_web_container.command) == tolist(["--sources", "hn,stackexchange,lemmy"])
    error_message = "Disabling the limit must leave the app command unchanged."
  }

  assert {
    condition = (
      { for entry in local.app_web_container.environment : entry.name => entry.value } == {
        EB_DATABASE_URL             = "postgresql://discover@127.0.0.1:6432/discover?sslmode=disable"
        EB_MANAGED_SCHEMA           = "1"
        QUEUE_URL                   = "https://sqs.eu-central-1.amazonaws.com/123456789012/test-collection"
        OTEL_EXPORTER_OTLP_ENDPOINT = "http://127.0.0.1:4318"
        EB_STATSD                   = "127.0.0.1:8125"
        EB_TRUST_PROXY_CLIENT_IP    = "0"
      } &&
      local.app_web_container.environment[length(local.app_web_container.environment) - 1].name == "EB_TRUST_PROXY_CLIENT_IP"
    )
    error_message = "Disabling the limit must append only EB_TRUST_PROXY_CLIENT_IP=0 to the app environment."
  }

  assert {
    condition     = !contains(keys(local.app_web_container), "entryPoint")
    error_message = "Disabling the limit must also leave the app image's entrypoint in effect."
  }
}
