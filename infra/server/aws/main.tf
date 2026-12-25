variable "admin_cidrs" {
  description = "IPv4 CIDR blocks allowed to reach SSH (port 22)."
  type        = list(string)

  validation {
    condition = (
      length(var.admin_cidrs) > 0 &&
      alltrue([
        for cidr in var.admin_cidrs :
        can(cidrhost(cidr, 0)) && !strcontains(cidr, ":") && tonumber(split("/", cidr)[1]) > 0
      ])
    )
    error_message = "admin_cidrs must contain one or more valid IPv4 CIDRs and must not allow 0.0.0.0/0."
  }
}

variable "budget_email" {
  description = "Private email address for AWS budget notifications."
  type        = string

  validation {
    condition     = trimspace(var.budget_email) != ""
    error_message = "budget_email must not be empty."
  }
}

variable "region" {
  description = "AWS region for the server and backup bucket."
  type        = string
  default     = "eu-central-1"
}

variable "budget_probe_usd" {
  description = "Optional temporary USD threshold for a budget email delivery test."
  type        = number
  default     = null

  validation {
    condition     = var.budget_probe_usd == null ? true : var.budget_probe_usd > 0
    error_message = "budget_probe_usd must be positive when set."
  }
}

resource "aws_lightsail_instance" "server" {
  name              = "earsburning-server"
  availability_zone = "${var.region}a"
  blueprint_id      = "ubuntu_24_04"
  bundle_id         = "small_3_0"
  ip_address_type   = "ipv4"
}

resource "aws_lightsail_static_ip" "server" {
  name = "earsburning-server-ip"
}

resource "aws_lightsail_static_ip_attachment" "server" {
  static_ip_name = aws_lightsail_static_ip.server.name
  instance_name  = aws_lightsail_instance.server.name
}

resource "aws_lightsail_instance_public_ports" "server" {
  instance_name = aws_lightsail_instance.server.name

  port_info {
    protocol  = "tcp"
    from_port = 80
    to_port   = 80
    cidrs     = ["0.0.0.0/0"]
  }

  port_info {
    protocol  = "tcp"
    from_port = 443
    to_port   = 443
    cidrs     = ["0.0.0.0/0"]
  }

  port_info {
    protocol          = "tcp"
    from_port         = 22
    to_port           = 22
    cidrs             = var.admin_cidrs
    cidr_list_aliases = ["lightsail-connect"]
  }
}

resource "aws_s3_bucket" "backups" {
  bucket_prefix       = "earsburning-backups-"
  object_lock_enabled = true
}

resource "aws_s3_bucket_public_access_block" "backups" {
  bucket                  = aws_s3_bucket.backups.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "backups" {
  bucket = aws_s3_bucket.backups.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "backups" {
  bucket = aws_s3_bucket.backups.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_object_lock_configuration" "backups" {
  bucket     = aws_s3_bucket.backups.id
  depends_on = [aws_s3_bucket_versioning.backups]

  rule {
    default_retention {
      mode = "GOVERNANCE"
      days = 14
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "backups" {
  bucket     = aws_s3_bucket.backups.id
  depends_on = [aws_s3_bucket_versioning.backups]

  rule {
    id     = "backup-retention"
    status = "Enabled"

    filter {}

    expiration {
      days = 14
    }

    noncurrent_version_expiration {
      noncurrent_days = 1
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

resource "aws_s3_bucket_policy" "backups" {
  bucket = aws_s3_bucket.backups.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "DenyInsecureTransport"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:*"
        Resource = [
          aws_s3_bucket.backups.arn,
          "${aws_s3_bucket.backups.arn}/*",
        ]
        Condition = {
          Bool = {
            "aws:SecureTransport" = "false"
          }
        }
      },
    ]
  })
}

resource "aws_iam_user" "backup" {
  name = "earsburning-backup"
}

resource "aws_iam_user_policy" "backup" {
  name = "earsburning-backup-put"
  user = aws_iam_user.backup.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "PutBackupsOnly"
        Effect   = "Allow"
        Action   = "s3:PutObject"
        Resource = "${aws_s3_bucket.backups.arn}/db/*"
      },
    ]
  })
}

resource "aws_budgets_budget" "monthly" {
  name         = "earsburning-monthly"
  budget_type  = "COST"
  limit_amount = "20"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_types {
    include_credit             = false
    include_discount           = true
    include_other_subscription = true
    include_recurring          = true
    include_refund             = false
    include_subscription       = true
    include_support            = true
    include_tax                = true
    include_upfront            = true
    use_blended                = false
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [trimspace(var.budget_email)]
  }
}

resource "aws_budgets_budget" "probe" {
  count        = var.budget_probe_usd == null ? 0 : 1
  name         = "earsburning-monthly-probe"
  budget_type  = "COST"
  limit_amount = tostring(var.budget_probe_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_types {
    include_credit             = false
    include_discount           = true
    include_other_subscription = true
    include_recurring          = true
    include_refund             = false
    include_subscription       = true
    include_support            = true
    include_tax                = true
    include_upfront            = true
    use_blended                = false
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [trimspace(var.budget_email)]
  }
}

output "static_ip" {
  description = "Static IPv4 address attached to the server."
  value       = aws_lightsail_static_ip.server.ip_address
}

output "backup_bucket" {
  description = "Name of the S3 bucket storing database backups."
  value       = aws_s3_bucket.backups.id
}
