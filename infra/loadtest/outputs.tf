output "cluster" {
  value = aws_ecs_cluster.stand.name
}

output "service" {
  value = one(aws_ecs_service.app[*].name)
}

output "alb_url" {
  value = var.deploy_compute ? "https://${aws_lb.app[0].dns_name}" : null
}

output "subnets" {
  value = local.subnets
}

output "generator_sg" {
  value = local.sg.generator
}

output "oneoff_sg" {
  value = local.sg.oneoff
}

output "task_definitions" {
  value = var.deploy_compute ? merge(
    { for role, task in aws_ecs_task_definition.generator : role => task.arn },
    { for kind, task in aws_ecs_task_definition.oneoff : kind => task.arn },
  ) : null
}

output "dashboard" {
  value = one(aws_cloudwatch_dashboard.stand[*].dashboard_name)
}

output "tuning_config" {
  value = var.tuning_config
}
