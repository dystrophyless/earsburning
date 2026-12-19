# Autoscaling and service discovery for the production app service (#215).
# Each task runs the web app, proxy, PgBouncer, worker and collector, so scaling
# tasks also scales queue consumers. Six tasks keep PgBouncer server connections
# well inside the db.t4g.micro connection limit.
variable "app_min_capacity" {
  type        = number
  default     = 1
  description = "Minimum app tasks. 1 saves cost; 2 keeps one task serving while another is replaced (HA and demos)."

  validation {
    condition     = var.app_min_capacity >= 1 && var.app_min_capacity <= 6 && floor(var.app_min_capacity) == var.app_min_capacity
    error_message = "app_min_capacity must be a whole number from 1 to the autoscaling maximum (6)."
  }
}

locals {
  # Keep the validation literal for app_min_capacity in sync with this maximum.
  app_max_capacity = 6
}

resource "aws_service_discovery_service" "app" {
  name = "app"
  dns_config {
    namespace_id   = aws_service_discovery_private_dns_namespace.pilot.id
    routing_policy = "MULTIVALUE"
    dns_records {
      ttl  = 10
      type = "A"
    }
  }
  tags = local.app_tags
}

resource "aws_appautoscaling_target" "app" {
  count              = local.app_on ? 1 : 0
  min_capacity       = var.app_min_capacity
  max_capacity       = local.app_max_capacity
  resource_id        = "service/${aws_ecs_cluster.pilot.name}/${aws_ecs_service.app[0].name}"
  scalable_dimension = "ecs:service:DesiredCount"
  service_namespace  = "ecs"
}

resource "aws_appautoscaling_policy" "app_cpu" {
  count              = local.app_on ? 1 : 0
  name               = "${local.app_name}-cpu"
  policy_type        = "TargetTrackingScaling"
  resource_id        = aws_appautoscaling_target.app[0].resource_id
  scalable_dimension = aws_appautoscaling_target.app[0].scalable_dimension
  service_namespace  = aws_appautoscaling_target.app[0].service_namespace
  target_tracking_scaling_policy_configuration {
    predefined_metric_specification {
      predefined_metric_type = "ECSServiceAverageCPUUtilization"
    }
    target_value       = 60
    scale_in_cooldown  = 300
    scale_out_cooldown = 60
  }
}

resource "aws_appautoscaling_policy" "app_requests" {
  count              = local.app_on ? 1 : 0
  name               = "${local.app_name}-requests"
  policy_type        = "TargetTrackingScaling"
  resource_id        = aws_appautoscaling_target.app[0].resource_id
  scalable_dimension = aws_appautoscaling_target.app[0].scalable_dimension
  service_namespace  = aws_appautoscaling_target.app[0].service_namespace
  target_tracking_scaling_policy_configuration {
    predefined_metric_specification {
      predefined_metric_type = "ALBRequestCountPerTarget"
      resource_label         = "${aws_lb.pilot.arn_suffix}/${aws_lb_target_group.app.arn_suffix}"
    }
    target_value       = 1000
    scale_in_cooldown  = 300
    scale_out_cooldown = 60
  }
}
