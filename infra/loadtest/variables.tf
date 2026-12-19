variable "deploy_compute" {
  type     = bool
  default  = false
  nullable = false

  validation {
    condition = !var.deploy_compute || alltrue([
      var.app_digest != null,
      var.proxy_stand_digest != null,
      var.pgbouncer_stand_digest != null,
      var.seed_digest != null,
      var.k6_digest != null,
      var.awscli_digest != null,
      var.adot_digest != null,
    ])
    error_message = "deploy_compute requires all seven image digests. Publish the images after the foundation phase."
  }
}

variable "app_digest" {
  type    = string
  default = null

  validation {
    condition     = var.app_digest == null || can(regex("^sha256:[0-9a-f]{64}$", var.app_digest))
    error_message = "app_digest must be a sha256 digest with 64 lowercase hexadecimal characters."
  }
}

variable "proxy_stand_digest" {
  type    = string
  default = null

  validation {
    condition     = var.proxy_stand_digest == null || can(regex("^sha256:[0-9a-f]{64}$", var.proxy_stand_digest))
    error_message = "proxy_stand_digest must be a sha256 digest with 64 lowercase hexadecimal characters."
  }
}

variable "pgbouncer_stand_digest" {
  type    = string
  default = null

  validation {
    condition     = var.pgbouncer_stand_digest == null || can(regex("^sha256:[0-9a-f]{64}$", var.pgbouncer_stand_digest))
    error_message = "pgbouncer_stand_digest must be a sha256 digest with 64 lowercase hexadecimal characters."
  }
}

variable "seed_digest" {
  type    = string
  default = null

  validation {
    condition     = var.seed_digest == null || can(regex("^sha256:[0-9a-f]{64}$", var.seed_digest))
    error_message = "seed_digest must be a sha256 digest with 64 lowercase hexadecimal characters."
  }
}

variable "k6_digest" {
  type    = string
  default = null

  validation {
    condition     = var.k6_digest == null || can(regex("^sha256:[0-9a-f]{64}$", var.k6_digest))
    error_message = "k6_digest must be a sha256 digest with 64 lowercase hexadecimal characters."
  }
}

variable "awscli_digest" {
  type    = string
  default = null

  validation {
    condition     = var.awscli_digest == null || can(regex("^sha256:[0-9a-f]{64}$", var.awscli_digest))
    error_message = "awscli_digest must be a sha256 digest with 64 lowercase hexadecimal characters."
  }
}

variable "adot_digest" {
  type    = string
  default = null

  validation {
    condition     = var.adot_digest == null || can(regex("^sha256:[0-9a-f]{64}$", var.adot_digest))
    error_message = "adot_digest must be a sha256 digest with 64 lowercase hexadecimal characters."
  }
}

variable "tuning_config" {
  type     = string
  default  = "before"
  nullable = false

  validation {
    condition     = contains(["before", "after"], var.tuning_config)
    error_message = "tuning_config must be before or after."
  }
}

variable "pool_max_client_conn" {
  type     = number
  default  = 100
  nullable = false

  validation {
    condition     = floor(var.pool_max_client_conn) == var.pool_max_client_conn && var.pool_max_client_conn >= 1 && var.pool_max_client_conn <= 10000
    error_message = "pool_max_client_conn must be an integer between 1 and 10000."
  }
}

variable "pool_default_size" {
  type     = number
  default  = 8
  nullable = false

  validation {
    condition     = floor(var.pool_default_size) == var.pool_default_size && var.pool_default_size >= 1 && var.pool_default_size <= 1000
    error_message = "pool_default_size must be an integer between 1 and 1000."
  }
}

variable "pool_reserve_size" {
  type     = number
  default  = 0
  nullable = false

  validation {
    condition     = floor(var.pool_reserve_size) == var.pool_reserve_size && var.pool_reserve_size >= 0 && var.pool_reserve_size <= 1000
    error_message = "pool_reserve_size must be an integer between 0 and 1000."
  }
}

variable "pool_min_size" {
  type     = number
  default  = 0
  nullable = false

  validation {
    condition     = floor(var.pool_min_size) == var.pool_min_size && var.pool_min_size >= 0 && var.pool_min_size <= 1000
    error_message = "pool_min_size must be an integer between 0 and 1000."
  }
}

variable "vpc_cidr" {
  type     = string
  default  = "172.20.0.0/16"
  nullable = false

  validation {
    condition = (
      can(regex("^172\\.(1[6-9]|2[0-9]|3[01])\\.", var.vpc_cidr)) &&
      try(cidrsubnet(var.vpc_cidr, 0, 0) == var.vpc_cidr, false) &&
      try(tonumber(split("/", var.vpc_cidr)[1]) >= 12 && tonumber(split("/", var.vpc_cidr)[1]) <= 26, false)
    )
    error_message = "vpc_cidr must be a canonical IPv4 block inside 172.16.0.0/12 with a prefix from /12 through /26 to fit two ALB subnets."
  }
}

variable "app_min_tasks" {
  type     = number
  default  = 1
  nullable = false

  validation {
    condition     = floor(var.app_min_tasks) == var.app_min_tasks && var.app_min_tasks >= 1 && var.app_min_tasks <= var.app_max_tasks
    error_message = "app_min_tasks must be a positive integer at most app_max_tasks."
  }
}

variable "app_max_tasks" {
  type     = number
  default  = 6
  nullable = false

  validation {
    condition     = floor(var.app_max_tasks) == var.app_max_tasks && var.app_max_tasks >= 1 && var.app_max_tasks <= 60
    error_message = "app_max_tasks must be an integer between 1 and 60."
  }
}

variable "generator_max_tasks" {
  type     = number
  default  = 16
  nullable = false

  validation {
    condition     = floor(var.generator_max_tasks) == var.generator_max_tasks && var.generator_max_tasks >= 2 && var.generator_max_tasks <= 60
    error_message = "generator_max_tasks must be an integer between 2 and 60 for at least one protocol and one browser task."
  }
}

variable "app_task_cpu" {
  type     = number
  default  = 256
  nullable = false
}

variable "app_task_memory" {
  type     = number
  default  = 1024
  nullable = false
}

variable "app_cpu" {
  type     = number
  default  = 112
  nullable = false
}

variable "app_memory" {
  type     = number
  default  = 224
  nullable = false
}

variable "proxy_cpu" {
  type     = number
  default  = 32
  nullable = false
}

variable "proxy_memory" {
  type     = number
  default  = 40
  nullable = false
}

variable "pgbouncer_cpu" {
  type     = number
  default  = 32
  nullable = false
}

variable "pgbouncer_memory" {
  type     = number
  default  = 40
  nullable = false
}

variable "worker_cpu" {
  type     = number
  default  = 80
  nullable = false
}

variable "worker_memory" {
  type     = number
  default  = 128
  nullable = false
}

variable "protocol_cpu" {
  type     = number
  default  = 4096
  nullable = false
}

variable "protocol_memory" {
  type     = number
  default  = 8192
  nullable = false
}

variable "browser_cpu" {
  type     = number
  default  = 2048
  nullable = false
}

variable "browser_memory" {
  type     = number
  default  = 8192
  nullable = false
}

variable "oneoff_cpu" {
  type     = number
  default  = 512
  nullable = false
}

variable "oneoff_memory" {
  type     = number
  default  = 1024
  nullable = false
}

variable "db_instance_class" {
  type     = string
  default  = "db.t4g.micro"
  nullable = false
}

variable "budget_usd" {
  type     = number
  default  = 60
  nullable = false

  validation {
    condition     = var.budget_usd > 0 && var.budget_usd <= 60
    error_message = "budget_usd must be greater than 0 and at most 60."
  }
}

variable "budget_alert_email" {
  type        = string
  nullable    = false
  description = "Operator email for the stand budget alerts."

  validation {
    condition     = can(regex("^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$", var.budget_alert_email))
    error_message = "budget_alert_email must be a valid email address."
  }
}

variable "stand_lifetime_hours" {
  type     = number
  default  = 8
  nullable = false

  validation {
    condition     = floor(var.stand_lifetime_hours) == var.stand_lifetime_hours && var.stand_lifetime_hours >= 1 && var.stand_lifetime_hours <= 24
    error_message = "stand_lifetime_hours must be an integer between 1 and 24."
  }
}

variable "final_cleanup_hours" {
  type     = number
  default  = 24
  nullable = false

  validation {
    condition     = floor(var.final_cleanup_hours) == var.final_cleanup_hours && var.final_cleanup_hours >= 1 && var.final_cleanup_hours <= 48
    error_message = "final_cleanup_hours must be an integer between 1 and 48."
  }
}
