resource "aws_ecr_repository" "stand" {
  for_each = toset(["app", "proxy-stand", "pgbouncer-stand", "seed", "k6", "awscli", "adot"])

  name         = "eb-loadtest/${each.key}"
  force_delete = true
}

resource "time_static" "created" {}

locals {
  repo             = { for name, repository in aws_ecr_repository.stand : name => repository.repository_url }
  created_at       = time_static.created.rfc3339
  expires_at       = timeadd(local.created_at, "${var.stand_lifetime_hours}h")
  final_cleanup_at = timeadd(local.expires_at, "${var.final_cleanup_hours}h")
}

output "registry" {
  value = local.repo
}

output "results_bucket" {
  value = local.results_bucket
}

output "stand_config" {
  value = {
    createdAt         = local.created_at
    expiresAt         = local.expires_at
    finalCleanupAt    = local.final_cleanup_at
    lifetimeHours     = var.stand_lifetime_hours
    finalCleanupHours = var.final_cleanup_hours
    appMinTasks       = var.app_min_tasks
    appMaxTasks       = var.app_max_tasks
    generatorMaxTasks = var.generator_max_tasks
    dbInstanceClass   = var.db_instance_class
    azCount           = length(local.azs)
    endpointCount     = length(local.interface_services)
    sizes = {
      appTaskCpu     = var.app_task_cpu
      appTaskMemory  = var.app_task_memory
      protocolCpu    = var.protocol_cpu
      protocolMemory = var.protocol_memory
      browserCpu     = var.browser_cpu
      browserMemory  = var.browser_memory
      oneoffCpu      = var.oneoff_cpu
      oneoffMemory   = var.oneoff_memory
    }
  }
}
