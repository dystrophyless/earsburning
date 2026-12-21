mock_provider "aws" {}
mock_provider "aws" { alias = "us_east_1" }
mock_provider "archive" {}

variables {
  app_release         = "0123456789ab"
  enable_https        = false
  db_password         = join("-", ["terraform", "mock", "only"])
  db_password_version = 1
  model_secret_arn    = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:test-drafts-abcdef"
}

override_data {
  target          = data.aws_subnets.available
  override_during = plan
  values          = { ids = ["subnet-00000000000000001", "subnet-00000000000000002"] }
}

override_resource {
  target          = aws_acm_certificate.pilot
  override_during = plan
  values          = { domain_validation_options = [] }
}

override_resource {
  target          = aws_acm_certificate.hosts
  override_during = plan
  values          = { domain_validation_options = [] }
}

# The dashboard body needs concrete metric dimensions and alarm ARNs at plan time.
override_resource {
  target          = aws_lb.pilot
  override_during = plan
  values = {
    arn        = "arn:aws:elasticloadbalancing:eu-central-1:123456789012:loadbalancer/app/test-pilot/0123456789abcdef"
    arn_suffix = "app/test-pilot/0123456789abcdef"
  }
}

override_resource {
  target          = aws_lb_target_group.app
  override_during = plan
  values = {
    arn        = "arn:aws:elasticloadbalancing:eu-central-1:123456789012:targetgroup/test-app/0123456789abcdef"
    arn_suffix = "targetgroup/test-app/0123456789abcdef"
  }
}

override_resource {
  target          = aws_route53_health_check.app
  override_during = plan
  values          = { id = "01234567-89ab-cdef-0123-456789abcdef" }
}

override_resource {
  target          = aws_cloudwatch_metric_alarm.down
  override_during = plan
  values          = { arn = "arn:aws:cloudwatch:eu-central-1:123456789012:alarm:earsburning-prod-down" }
}

override_resource {
  target          = aws_cloudwatch_metric_alarm.errors
  override_during = plan
  values          = { arn = "arn:aws:cloudwatch:eu-central-1:123456789012:alarm:earsburning-prod-5xx" }
}

override_resource {
  target          = aws_cloudwatch_metric_alarm.latency
  override_during = plan
  values          = { arn = "arn:aws:cloudwatch:eu-central-1:123456789012:alarm:earsburning-prod-p95-latency" }
}

# Valid ARNs for the existing relay and on-call Lambda dependencies.
override_resource {
  target          = aws_sns_topic.alerts
  override_during = plan
  values          = { arn = "arn:aws:sns:eu-central-1:123456789012:earsburning-prod-alerts" }
}

override_resource {
  target          = aws_sns_topic.alerts_us_east_1
  override_during = plan
  values          = { arn = "arn:aws:sns:us-east-1:123456789012:earsburning-prod-alerts-us-east-1" }
}

override_resource {
  target          = aws_iam_role.alert_lambda
  override_during = plan
  values          = { arn = "arn:aws:iam::123456789012:role/earsburning-prod-alerts" }
}

override_resource {
  target          = aws_iam_role.oncall_lambda
  override_during = plan
  values          = { arn = "arn:aws:iam::123456789012:role/earsburning-prod-oncall" }
}

override_resource {
  target          = aws_lambda_function.alerts
  override_during = plan
  values          = { arn = "arn:aws:lambda:eu-central-1:123456789012:function:earsburning-prod-alerts" }
}

override_resource {
  target          = aws_lambda_function.oncall
  override_during = plan
  values          = { arn = "arn:aws:lambda:eu-central-1:123456789012:function:earsburning-prod-oncall" }
}

override_resource {
  target          = aws_secretsmanager_secret.alerts
  override_during = plan
  values          = { arn = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:earsburning-alerts-telegram-abcdef" }
}

override_resource {
  target          = aws_cloudwatch_log_group.alert_lambda
  override_during = plan
  values          = { arn = "arn:aws:logs:eu-central-1:123456789012:log-group:/aws/lambda/earsburning-prod-alerts" }
}

override_resource {
  target          = aws_cloudwatch_log_group.oncall_lambda
  override_during = plan
  values          = { arn = "arn:aws:logs:eu-central-1:123456789012:log-group:/aws/lambda/earsburning-prod-oncall" }
}

override_resource {
  target          = aws_cloudwatch_log_group.app
  override_during = plan
  values          = { arn = "arn:aws:logs:eu-central-1:123456789012:log-group:/earsburning/app" }
}

# The probe role and schedule assertions also need concrete ARN values.
override_resource {
  target          = aws_iam_role.app_probe
  override_during = plan
  values          = { arn = "arn:aws:iam::123456789012:role/earsburning-prod-app-probe" }
}

override_resource {
  target          = aws_lambda_function.app_probe
  override_during = plan
  values          = { arn = "arn:aws:lambda:us-east-1:123456789012:function:earsburning-prod-app-probe" }
}

override_resource {
  target          = aws_cloudwatch_event_rule.app_probe
  override_during = plan
  values          = { arn = "arn:aws:events:us-east-1:123456789012:rule/earsburning-prod-app-probe" }
}

override_resource {
  target          = aws_cloudwatch_log_group.app_probe
  override_during = plan
  values          = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:/aws/lambda/earsburning-prod-app-probe" }
}

run "probe" {
  command = plan

  plan_options {
    target = [aws_cloudwatch_metric_alarm.unreachable_shadow, aws_cloudwatch_metric_alarm.unreachable, aws_cloudwatch_dashboard.prod]
  }

  assert {
    condition = (
      var.outage_probe_stage == "probe" &&
      length(aws_route53_health_check.app) == 1 &&
      aws_route53_health_check.app[0].type == "HTTPS" &&
      aws_route53_health_check.app[0].fqdn == "app.earsburning.app" &&
      aws_route53_health_check.app[0].port == 443 &&
      aws_route53_health_check.app[0].resource_path == "/healthz" &&
      aws_route53_health_check.app[0].request_interval == 10 &&
      aws_route53_health_check.app[0].failure_threshold == 3 &&
      aws_route53_health_check.app[0].enable_sni &&
      !aws_route53_health_check.app[0].measure_latency &&
      aws_route53_health_check.app[0].tags["Name"] == "earsburning-prod-app-healthz"
    )
    error_message = "The default rollout stage must retain the existing Route 53 health check."
  }

  assert {
    condition = (
      aws_cloudwatch_metric_alarm.unreachable[0].alarm_name == "earsburning-prod-unreachable" &&
      aws_cloudwatch_metric_alarm.unreachable[0].alarm_description == "External Route 53 probe of https://app.earsburning.app/healthz failed 3 times at 10 s intervals. Runbook: Production SLOs and alerts." &&
      aws_cloudwatch_metric_alarm.unreachable[0].namespace == "AWS/Route53" &&
      aws_cloudwatch_metric_alarm.unreachable[0].metric_name == "HealthCheckStatus" &&
      aws_cloudwatch_metric_alarm.unreachable[0].dimensions == tomap({ HealthCheckId = aws_route53_health_check.app[0].id }) &&
      aws_cloudwatch_metric_alarm.unreachable[0].statistic == "Minimum" &&
      aws_cloudwatch_metric_alarm.unreachable[0].period == 60 &&
      aws_cloudwatch_metric_alarm.unreachable[0].evaluation_periods == 1 &&
      aws_cloudwatch_metric_alarm.unreachable[0].datapoints_to_alarm == 1 &&
      aws_cloudwatch_metric_alarm.unreachable[0].threshold == 1 &&
      aws_cloudwatch_metric_alarm.unreachable[0].comparison_operator == "LessThanThreshold" &&
      aws_cloudwatch_metric_alarm.unreachable[0].treat_missing_data == "breaching" &&
      aws_cloudwatch_metric_alarm.unreachable[0].alarm_actions == toset([aws_sns_topic.alerts_us_east_1[0].arn]) &&
      aws_cloudwatch_metric_alarm.unreachable[0].ok_actions == toset([aws_sns_topic.alerts_us_east_1[0].arn]) &&
      aws_cloudwatch_metric_alarm.unreachable[0].tags == tomap({ Issue = "195", Stage = "production" })
    )
    error_message = "The probe stage must preserve the live Route 53 alarm configuration."
  }

  assert {
    condition = (
      length(aws_cloudwatch_metric_alarm.unreachable_shadow) == 1 &&
      aws_cloudwatch_metric_alarm.unreachable_shadow[0].alarm_name == "earsburning-prod-unreachable-shadow" &&
      aws_cloudwatch_metric_alarm.unreachable_shadow[0].alarm_description == local.probe_description &&
      aws_cloudwatch_metric_alarm.unreachable_shadow[0].namespace == "earsburning/Probe" &&
      aws_cloudwatch_metric_alarm.unreachable_shadow[0].metric_name == "AppHealthz" &&
      aws_cloudwatch_metric_alarm.unreachable_shadow[0].dimensions == tomap({ Host = "app.earsburning.app" }) &&
      aws_cloudwatch_metric_alarm.unreachable_shadow[0].statistic == "Maximum" &&
      aws_cloudwatch_metric_alarm.unreachable_shadow[0].period == 10 &&
      aws_cloudwatch_metric_alarm.unreachable_shadow[0].evaluation_periods == 3 &&
      aws_cloudwatch_metric_alarm.unreachable_shadow[0].datapoints_to_alarm == 3 &&
      aws_cloudwatch_metric_alarm.unreachable_shadow[0].threshold == 1 &&
      aws_cloudwatch_metric_alarm.unreachable_shadow[0].comparison_operator == "LessThanThreshold" &&
      aws_cloudwatch_metric_alarm.unreachable_shadow[0].treat_missing_data == "breaching" &&
      length(coalesce(aws_cloudwatch_metric_alarm.unreachable_shadow[0].alarm_actions, toset([]))) == 0 &&
      length(coalesce(aws_cloudwatch_metric_alarm.unreachable_shadow[0].ok_actions, toset([]))) == 0 &&
      length(coalesce(aws_cloudwatch_metric_alarm.unreachable_shadow[0].insufficient_data_actions, toset([]))) == 0
    )
    error_message = "The shadow alarm must evaluate three 10-second slots without taking any action."
  }

  assert {
    condition = jsonencode(jsondecode(aws_iam_role_policy.app_probe[0].policy)) == jsonencode({
      Version = "2012-10-17"
      Statement = [
        {
          Effect    = "Allow"
          Action    = "cloudwatch:PutMetricData"
          Resource  = "*"
          Condition = { StringEquals = { "cloudwatch:namespace" = "earsburning/Probe" } }
        },
        {
          Effect   = "Allow"
          Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
          Resource = "${aws_cloudwatch_log_group.app_probe[0].arn}:*"
        },
      ]
    })
    error_message = "The probe role policy may write only its namespace and log streams."
  }

  assert {
    condition = (
      aws_cloudwatch_log_group.app_probe[0].name == "/aws/lambda/earsburning-prod-app-probe" &&
      aws_cloudwatch_log_group.app_probe[0].retention_in_days == 14 &&
      aws_lambda_function.app_probe[0].function_name == "earsburning-prod-app-probe" &&
      aws_lambda_function.app_probe[0].runtime == "python3.12" &&
      one(aws_lambda_function.app_probe[0].architectures) == "arm64" &&
      aws_lambda_function.app_probe[0].memory_size == 128 &&
      aws_lambda_function.app_probe[0].timeout == 730 &&
      one(aws_lambda_function.app_probe[0].environment).variables == tomap({
        PROBE_URL        = "https://app.earsburning.app/healthz"
        METRIC_NAMESPACE = "earsburning/Probe"
        METRIC_NAME      = "AppHealthz"
        METRIC_HOST      = "app.earsburning.app"
      })
    )
    error_message = "The probe Lambda must use the expected runtime, bounds, and public metric configuration."
  }

  assert {
    condition = (
      aws_cloudwatch_event_rule.app_probe[0].schedule_expression == "cron(0/10 * * * ? *)" &&
      one(aws_cloudwatch_event_target.app_probe[0].retry_policy).maximum_retry_attempts == 2 &&
      one(aws_cloudwatch_event_target.app_probe[0].retry_policy).maximum_event_age_in_seconds == 300 &&
      aws_lambda_function_event_invoke_config.app_probe[0].maximum_retry_attempts == 0 &&
      aws_lambda_function_event_invoke_config.app_probe[0].maximum_event_age_in_seconds == 300 &&
      aws_cloudwatch_event_target.app_probe[0].rule == aws_cloudwatch_event_rule.app_probe[0].name &&
      aws_cloudwatch_event_target.app_probe[0].arn == aws_lambda_function.app_probe[0].arn &&
      aws_lambda_permission.app_probe[0].source_arn == aws_cloudwatch_event_rule.app_probe[0].arn &&
      aws_lambda_permission.app_probe[0].function_name == aws_lambda_function.app_probe[0].function_name &&
      aws_lambda_permission.app_probe[0].principal == "events.amazonaws.com"
    )
    error_message = "EventBridge must invoke the probe every 10 minutes with the specified retry limits."
  }

  assert {
    condition = one([
      for widget in jsondecode(aws_cloudwatch_dashboard.prod.dashboard_body).widgets :
      widget.properties.metrics[0] if widget.x == 12 && widget.y == 21
    ]) == ["AWS/Route53", "HealthCheckStatus", "HealthCheckId", aws_route53_health_check.app[0].id]
    error_message = "The external probe dashboard widget must still show the Route 53 metric."
  }
}

run "switch" {
  command = plan

  variables {
    outage_probe_stage = "switch"
  }

  plan_options {
    target = [aws_cloudwatch_metric_alarm.unreachable_shadow, aws_cloudwatch_metric_alarm.unreachable, aws_cloudwatch_dashboard.prod, aws_route53_health_check.app]
  }

  assert {
    condition = (
      length(aws_cloudwatch_metric_alarm.unreachable_shadow) == 0 &&
      length(aws_route53_health_check.app) == 1
    )
    error_message = "Switch must remove the shadow alarm and retain the Route 53 health check."
  }

  assert {
    condition = (
      aws_cloudwatch_metric_alarm.unreachable[0].alarm_name == "earsburning-prod-unreachable" &&
      aws_cloudwatch_metric_alarm.unreachable[0].alarm_description == local.probe_description &&
      aws_cloudwatch_metric_alarm.unreachable[0].namespace == "earsburning/Probe" &&
      aws_cloudwatch_metric_alarm.unreachable[0].metric_name == "AppHealthz" &&
      aws_cloudwatch_metric_alarm.unreachable[0].dimensions == tomap({ Host = "app.earsburning.app" }) &&
      aws_cloudwatch_metric_alarm.unreachable[0].statistic == "Maximum" &&
      aws_cloudwatch_metric_alarm.unreachable[0].period == 10 &&
      aws_cloudwatch_metric_alarm.unreachable[0].evaluation_periods == 3 &&
      aws_cloudwatch_metric_alarm.unreachable[0].datapoints_to_alarm == 3 &&
      aws_cloudwatch_metric_alarm.unreachable[0].threshold == 1 &&
      aws_cloudwatch_metric_alarm.unreachable[0].comparison_operator == "LessThanThreshold" &&
      aws_cloudwatch_metric_alarm.unreachable[0].treat_missing_data == "breaching" &&
      aws_cloudwatch_metric_alarm.unreachable[0].alarm_actions == toset([aws_sns_topic.alerts_us_east_1[0].arn]) &&
      aws_cloudwatch_metric_alarm.unreachable[0].ok_actions == toset([aws_sns_topic.alerts_us_east_1[0].arn])
    )
    error_message = "Switch must keep the live alarm name and delivery path and adopt the shadow alarm settings."
  }

  assert {
    condition = one([
      for widget in jsondecode(aws_cloudwatch_dashboard.prod.dashboard_body).widgets :
      widget.properties.metrics[0] if widget.x == 12 && widget.y == 21
    ]) == ["earsburning/Probe", "AppHealthz", "Host", "app.earsburning.app"]
    error_message = "The external probe dashboard widget must switch to the Lambda metric."
  }
}

run "retire" {
  command = plan

  variables {
    outage_probe_stage = "retire"
  }

  plan_options {
    target = [aws_cloudwatch_metric_alarm.unreachable_shadow, aws_cloudwatch_metric_alarm.unreachable, aws_cloudwatch_dashboard.prod, aws_route53_health_check.app]
  }

  assert {
    condition = (
      length(aws_route53_health_check.app) == 0 &&
      length(aws_cloudwatch_metric_alarm.unreachable_shadow) == 0 &&
      aws_cloudwatch_metric_alarm.unreachable[0].namespace == "earsburning/Probe"
    )
    error_message = "Retire must remove the Route 53 health check while keeping the live Lambda metric alarm."
  }
}

run "invalid_stage" {
  command = plan

  variables {
    outage_probe_stage = "invalid"
  }

  expect_failures = [var.outage_probe_stage]
}
