resource "aws_cloudwatch_log_group" "compute" {
  for_each          = var.deploy_compute ? toset(["app", "generator", "oneoff"]) : toset([])
  name              = "/eb-loadtest/${each.key}"
  retention_in_days = 1
}

resource "aws_cloudwatch_log_group" "container_insights" {
  count             = var.deploy_compute ? 1 : 0
  name              = "/aws/ecs/containerinsights/${aws_ecs_cluster.stand.name}/performance"
  retention_in_days = 1
}

locals {
  compute_region = "eu-central-1"
  compute_logging = {
    for name, group in aws_cloudwatch_log_group.compute : name => {
      logDriver = "awslogs"
      options = {
        awslogs-group         = group.name
        awslogs-region        = local.compute_region
        awslogs-stream-prefix = "ecs"
      }
    }
  }

  app_adot = var.deploy_compute ? {
    name      = "adot"
    essential = false
    image     = "${local.repo.adot}@${var.adot_digest}"
    cpu       = 0
    memory    = 192
    command   = ["--config=env:AOT_CONFIG_CONTENT"]
    environment = [{
      name = "AOT_CONFIG_CONTENT"
      value = yamlencode({
        receivers = {
          otlp   = { protocols = { http = { endpoint = "127.0.0.1:4318" } } }
          statsd = { endpoint = "127.0.0.1:8125", aggregation_interval = "60s" }
        }
        processors = { batch = { timeout = "5s" } }
        exporters = {
          awsxray = { region = local.compute_region }
          awsemf = {
            region                  = local.compute_region
            namespace               = "eb-loadtest/App"
            log_group_name          = aws_cloudwatch_log_group.compute["app"].name
            log_stream_name         = "metrics"
            dimension_rollup_option = "NoDimensionRollup"
          }
        }
        service = { pipelines = {
          traces  = { receivers = ["otlp"], processors = ["batch"], exporters = ["awsxray"] }
          metrics = { receivers = ["statsd"], processors = ["batch"], exporters = ["awsemf"] }
        } }
      })
    }]
    logConfiguration = local.compute_logging.app
  } : null
}

resource "aws_cloudwatch_dashboard" "stand" {
  count          = var.deploy_compute ? 1 : 0
  dashboard_name = "eb-loadtest"
  dashboard_body = jsonencode({
    widgets = [
      {
        type = "metric", x = 0, y = 0, width = 12, height = 6
        properties = {
          title = "ALB requests and errors", region = local.compute_region, period = 60, stat = "Sum"
          metrics = [for metric in ["RequestCount", "HTTPCode_ELB_5XX_Count", "HTTPCode_Target_5XX_Count"] :
            ["AWS/ApplicationELB", metric, "LoadBalancer", aws_lb.app[0].arn_suffix]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 0, width = 12, height = 6
        properties = {
          title = "ALB target response time", region = local.compute_region, period = 60
          metrics = [for stat in ["p50", "p95", "p99"] :
            ["AWS/ApplicationELB", "TargetResponseTime", "LoadBalancer", aws_lb.app[0].arn_suffix, { stat = stat }]
          ]
        }
      },
      {
        type = "metric", x = 0, y = 6, width = 12, height = 6
        properties = {
          title = "ECS service CPU, memory and running tasks", region = local.compute_region, period = 60
          metrics = [
            ["AWS/ECS", "CPUUtilization", "ClusterName", aws_ecs_cluster.stand.name, "ServiceName", local.app_service_name],
            ["AWS/ECS", "MemoryUtilization", "ClusterName", aws_ecs_cluster.stand.name, "ServiceName", local.app_service_name],
            ["ECS/ContainerInsights", "RunningTaskCount", "ClusterName", aws_ecs_cluster.stand.name, "ServiceName", local.app_service_name, { yAxis = "right" }],
          ]
        }
      },
      {
        type = "metric", x = 12, y = 6, width = 12, height = 6
        properties = {
          title = "Generator task CPU, memory and network", region = local.compute_region, period = 60
          metrics = [for pair in setproduct(keys(aws_ecs_task_definition.generator), ["CpuUtilized", "MemoryUtilized", "NetworkRxBytes", "NetworkTxBytes"]) : [
            "ECS/ContainerInsights", pair[1], "ClusterName", aws_ecs_cluster.stand.name,
            "TaskDefinitionFamily", aws_ecs_task_definition.generator[pair[0]].family,
            { label = join(" ", pair), yAxis = startswith(pair[1], "Network") ? "right" : "left" },
          ]]
        }
      },
      {
        type = "metric", x = 0, y = 12, width = 12, height = 6
        properties = {
          title = "RDS CPU and database connections", region = local.compute_region, period = 60, stat = "Maximum"
          metrics = [
            ["AWS/RDS", "CPUUtilization", "DBInstanceIdentifier", local.db_id],
            ["AWS/RDS", "DatabaseConnections", "DBInstanceIdentifier", local.db_id, { yAxis = "right" }],
          ]
        }
      },
      {
        type = "metric", x = 12, y = 12, width = 12, height = 6
        properties = {
          title = "SQS backlog and age", region = local.compute_region, period = 60, stat = "Maximum"
          metrics = [
            ["AWS/SQS", "ApproximateNumberOfMessagesVisible", "QueueName", aws_sqs_queue.stand.name],
            ["AWS/SQS", "ApproximateAgeOfOldestMessage", "QueueName", aws_sqs_queue.stand.name, { yAxis = "right" }],
          ]
        }
      },
    ]
  })
}
