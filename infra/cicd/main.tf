# GitHub Actions access to production (#206): a deploy role for the protected
# production environment, a read-only plan role for PR previews, and the GitHub
# environments and variables the workflows read. An administrator applies this
# root once (docs/infra/pilot.md, "Production deploys from GitHub").

variable "state_bucket" {
  type        = string
  description = "Existing encrypted Terraform state bucket (infra/bootstrap output)."
}
variable "github_subject" {
  type        = string
  default     = "repo:dystrophyless/earsburning"
  description = "Exact OIDC subject prefix. Select the immutable form when GitHub issues repository IDs in the subject."
  validation {
    condition = contains([
      "repo:dystrophyless/earsburning",
      "repo:dystrophyless@211993896/earsburning@1495246269",
    ], var.github_subject)
    error_message = "The subject must identify dystrophyless/earsburning."
  }
}

variable "production_reviewer_ids" {
  type        = list(number)
  description = "Numeric GitHub user IDs that must approve production deploys."
  validation {
    condition     = length(var.production_reviewer_ids) > 0
    error_message = "Production needs at least one required reviewer."
  }
}
locals {
  repo      = "earsburning"
  region    = "eu-central-1"
  account   = data.aws_caller_identity.current.account_id
  issuer    = "token.actions.githubusercontent.com"
  cluster   = "earsburning-pilot"
  arn       = "arn:aws:%s:${local.region}:${local.account}:%s"
  bucket    = "arn:aws:s3:::${var.state_bucket}"
  pilot     = "${local.bucket}/pilot/terraform.tfstate"
  standing  = "${local.bucket}/standing/terraform.tfstate"
  app_repo  = format(local.arn, "ecr", "repository/earsburning-app")
  service   = format(local.arn, "ecs", "service/${local.cluster}/earsburning-app")
  migration = format(local.arn, "ecs", "task-definition/earsburning-app-migrate:*")
  app_tasks = [format(local.arn, "ecs", "task-definition/earsburning-app:*"), local.migration]
  ecs_roles = [for r in ["earsburning-app-exec", "earsburning-app-task"] : "arn:aws:iam::${local.account}:role/${r}"]
  trust = { for role, context in { deploy = "environment:production", plan = "pull_request" } : role => jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow", Action = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = data.aws_iam_openid_connect_provider.github.arn }
      Condition = { StringEquals = {
        "${local.issuer}:aud" = "sts.amazonaws.com"
        "${local.issuer}:sub" = "${var.github_subject}:${context}"
      } }
    }]
  }) }

  # The backend lists the default workspace path during initialization.
  state_list = { for role, prefixes in {
    deploy = ["", "env:/", "pilot/*"]
    plan   = ["", "env:/", "pilot/*", "standing/*"]
    } : role => {
    Effect    = "Allow"
    Action    = "s3:ListBucket"
    Resource  = local.bucket
    Condition = { StringLike = { "s3:prefix" = prefixes } }
  } }

  # Preserve the existing preview statements and order. The deploy role uses
  # the broader project reads below instead of duplicating this subset.
  preview_release_reads = [
    # These discovery APIs do not expose a usable resource ARN for these calls.
    {
      Effect = "Allow", Resource = "*"
      Action = [
        "ec2:DescribeVpcs", "ec2:DescribeSubnets", "ec2:DescribeSecurityGroups", "ec2:DescribeSecurityGroupRules",
        "elasticloadbalancing:DescribeLoadBalancers", "elasticloadbalancing:DescribeLoadBalancerAttributes",
        "elasticloadbalancing:DescribeListeners", "elasticloadbalancing:DescribeListenerAttributes",
        "elasticloadbalancing:DescribeRules", "elasticloadbalancing:DescribeTags",
        "elasticloadbalancing:DescribeTargetGroups", "elasticloadbalancing:DescribeTargetGroupAttributes",
        "ecs:DescribeTaskDefinition", "logs:DescribeLogGroups",
      ]
      Condition = { StringEquals = { "aws:RequestedRegion" = local.region } }
    },
    {
      Effect = "Allow", Resource = local.app_repo
      Action = ["ecr:DescribeImages", "ecr:DescribeRepositories", "ecr:ListTagsForResource"]
    },
    { Effect = "Allow", Action = "ecs:DescribeClusters", Resource = format(local.arn, "ecs", "cluster/${local.cluster}") },
    { Effect = "Allow", Action = "ecs:DescribeServices", Resource = local.service },
    { Effect = "Allow", Action = ["servicediscovery:GetService", "servicediscovery:ListTagsForResource"], Resource = format(local.arn, "servicediscovery", "service/*") }, # #215
    { Effect = "Allow", Action = "ecs:ListTagsForResource", Resource = concat(local.app_tasks, [local.service, format(local.arn, "ecs", "cluster/${local.cluster}")]) },
    { Effect = "Allow", Action = ["iam:GetRole", "iam:GetRolePolicy", "iam:ListRolePolicies", "iam:ListAttachedRolePolicies", "iam:ListInstanceProfilesForRole"], Resource = local.ecs_roles },
    { Effect = "Allow", Action = ["logs:ListTagsForResource", "logs:ListTagsLogGroup"], Resource = format(local.arn, "logs", "log-group:/earsburning/app*") },
  ]

  release_reads = [
    # AWS provider 6.x reads the instance by resource ID with a filter, which IAM authorizes against db:*.
    { Effect = "Allow", Action = "rds:DescribeDBInstances", Resource = format(local.arn, "rds", "db:*") }, # #277
    { Effect = "Allow", Action = ["rds:DescribeDBSubnetGroups", "rds:ListTagsForResource"], Resource = [format(local.arn, "rds", "db:earsburning-app"), format(local.arn, "rds", "subgrp:earsburning-app")] },
    { Effect = "Allow", Action = ["secretsmanager:DescribeSecret", "secretsmanager:GetResourcePolicy", "secretsmanager:ListSecretVersionIds"], Resource = format(local.arn, "secretsmanager", "secret:earsburning-app-db-*") },
    { Effect = "Allow", Action = ["sqs:GetQueueAttributes", "sqs:GetQueueUrl", "sqs:ListQueueTags"], Resource = format(local.arn, "sqs", "earsburning-app-collection*") },
    # The HTTPS listener depends on ACM validation and the pilot DNS zone.
    { Effect = "Allow", Action = ["acm:DescribeCertificate", "acm:ListTagsForCertificate"], Resource = format(local.arn, "acm", "certificate/*") },
    { Effect = "Allow", Action = ["route53:GetHostedZone", "route53:GetChange", "route53:ListResourceRecordSets", "route53:ListTagsForResource", "route53:GetDNSSEC"], Resource = ["arn:aws:route53:::hostedzone/*", "arn:aws:route53:::change/*"] },
  ]

  # Pilot refresh also reaches resources outside the release task graph (#273).
  # Share only the project reads. The standing SSM parameter stays preview-only.
  # AWS Budgets uses ViewBudget for DescribeBudget and its notification/subscriber reads.
  project_reads = [
    {
      Effect = "Allow"
      Action = ["ecs:DescribeClusters", "ecs:DescribeServices", "ecs:ListTagsForResource"]
      Resource = [
        format(local.arn, "ecs", "cluster/earsburning-*"), format(local.arn, "ecs", "service/earsburning-*/*"),
        format(local.arn, "ecs", "task-definition/earsburning-*:*"),
      ]
    },
    {
      Effect   = "Allow"
      Action   = ["ecr:DescribeImages", "ecr:DescribeRepositories", "ecr:GetLifecyclePolicy", "ecr:ListTagsForResource"]
      Resource = format(local.arn, "ecr", "repository/earsburning-*")
    },
    {
      Effect   = "Allow"
      Action   = ["logs:ListTagsForResource", "logs:ListTagsLogGroup"]
      Resource = [format(local.arn, "logs", "log-group:/earsburning/*"), format(local.arn, "logs", "log-group:/aws/lambda/earsburning-*")]
    },
    {
      Effect   = "Allow"
      Action   = ["cloudwatch:DescribeAlarms", "cloudwatch:GetDashboard", "cloudwatch:ListTagsForResource"]
      Resource = [format(local.arn, "cloudwatch", "alarm:earsburning-*"), "arn:aws:cloudwatch::${local.account}:dashboard/earsburning-*"]
    },
    { Effect = "Allow", Action = ["dynamodb:DescribeTable", "dynamodb:DescribeContinuousBackups", "dynamodb:DescribeTimeToLive", "dynamodb:ListTagsOfResource"], Resource = format(local.arn, "dynamodb", "table/earsburning-*") },
    { Effect = "Allow", Action = "codebuild:BatchGetProjects", Resource = format(local.arn, "codebuild", "project/earsburning-*") },
    {
      Effect   = "Allow"
      Action   = ["lambda:GetFunction", "lambda:GetFunctionCodeSigningConfig", "lambda:GetPolicy", "lambda:GetRuntimeManagementConfig", "lambda:ListVersionsByFunction", "lambda:ListTags"]
      Resource = format(local.arn, "lambda", "function:earsburning-*")
    },
    { Effect = "Allow", Action = ["sns:GetTopicAttributes", "sns:GetSubscriptionAttributes", "sns:ListTagsForResource"], Resource = format(local.arn, "sns", "earsburning-*") },
    {
      Effect   = "Allow"
      Action   = ["secretsmanager:DescribeSecret", "secretsmanager:GetResourcePolicy", "secretsmanager:ListSecretVersionIds"]
      Resource = format(local.arn, "secretsmanager", "secret:earsburning-*")
    },
    # Cloud Map IDs are generated by AWS and have no project name in the ARN.
    {
      Effect   = "Allow"
      Action   = ["servicediscovery:GetNamespace", "servicediscovery:GetService", "servicediscovery:ListTagsForResource"]
      Resource = [format(local.arn, "servicediscovery", "namespace/*"), format(local.arn, "servicediscovery", "service/*")]
    },
    { Effect = "Allow", Action = ["budgets:ViewBudget", "budgets:ListTagsForResource"], Resource = "arn:aws:budgets::${local.account}:budget/earsburning-*" },
    {
      Effect   = "Allow"
      Action   = ["iam:GetRole", "iam:GetRolePolicy", "iam:ListRolePolicies", "iam:ListAttachedRolePolicies", "iam:ListInstanceProfilesForRole"]
      Resource = "arn:aws:iam::${local.account}:role/earsburning-*"
    },
    { Effect = "Allow", Action = ["s3:GetBucket*", "s3:GetAccelerateConfiguration", "s3:GetEncryptionConfiguration", "s3:GetLifecycleConfiguration", "s3:GetReplicationConfiguration", "s3:ListBucket"], Resource = "arn:aws:s3:::earsburning-build-*" },
    { Effect = "Allow", Action = ["s3:GetObject", "s3:GetObjectTagging"], Resource = "arn:aws:s3:::earsburning-build-*/build/*" },
  ]

  deploy_refresh = [
    {
      Effect = "Allow", Resource = "*"
      Action = [
        "ecs:DescribeTaskDefinition", "logs:DescribeLogGroups", "sts:GetCallerIdentity", "ec2:Describe*", "elasticloadbalancing:Describe*",
        "elasticloadbalancing:GetLoadBalancerWebACL", "logs:DescribeMetricFilters",
        "application-autoscaling:Describe*", "application-autoscaling:ListTagsForResource",
        "wafv2:GetWebACLForResource", "wafv2:ListWebACLs",
        # These tag and subscription reads need wildcard scope in IAM simulation.
        "servicediscovery:ListTagsForResource", "sns:GetSubscriptionAttributes",
      ]
      Condition = { StringEquals = { "aws:RequestedRegion" = local.region } }
    },
    { Effect = "Allow", Action = ["wafv2:GetWebACL", "wafv2:ListTagsForResource", "wafv2:ListResourcesForWebACL"], Resource = format(local.arn, "wafv2", "regional/webacl/earsburning-*/*") },
    { Effect = "Allow", Action = ["secretsmanager:DescribeSecret", "secretsmanager:GetResourcePolicy", "secretsmanager:ListSecretVersionIds"], Resource = format(local.arn, "secretsmanager", "secret:earsburning/prod/*") },
    { Effect = "Allow", Action = "sns:ListSubscriptionsByTopic", Resource = format(local.arn, "sns", "earsburning-*") },
    { Effect = "Allow", Action = "s3:ListTagsForResource", Resource = "arn:aws:s3:::earsburning-build-*" },
  ]

  # Additional reads for full previews of the pilot and standing roots.
  plan_reads = [
    {
      Effect = "Allow", Resource = "*"
      Action = [
        "ec2:DescribeVpcs", "ec2:DescribeSubnets", "ec2:DescribeSecurityGroups", "ec2:DescribeSecurityGroupRules",
        "elasticloadbalancing:Describe*", "ecs:DescribeTaskDefinition", "logs:DescribeLogGroups",
        "route53:ListHostedZones", "acm:ListCertificates", "application-autoscaling:Describe*",
        "application-autoscaling:ListTagsForResource", "ssm:DescribeParameters", "ce:ListCostAllocationTags",
      ]
    },
  ]

  standing_reads = [
    { Effect = "Allow", Action = ["ssm:GetParameter", "ssm:ListTagsForResource"], Resource = format(local.arn, "ssm", "parameter/earsburning/dev/verified") },
  ]
}

data "aws_caller_identity" "current" {}
# Created once by an administrator; the standing DEV roles already trust it.
data "aws_iam_openid_connect_provider" "github" {
  url = "https://${local.issuer}"
}

# Deploy role: production environment only (main-only through the GitHub branch policy below).
resource "aws_iam_role" "deploy" {
  name                 = "earsburning-prod-deploy"
  assume_role_policy   = local.trust.deploy
  max_session_duration = 3600
}
resource "aws_iam_role_policy" "deploy" {
  name = "deploy-production"
  role = aws_iam_role.deploy.id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat(local.release_reads, local.project_reads, local.deploy_refresh, [
    local.state_list.deploy,
    { Effect = "Allow", Action = "s3:GetObject", Resource = [local.pilot, "${local.pilot}.tflock"] },
    { Effect = "Allow", Action = "s3:PutObject", Resource = [local.pilot, "${local.pilot}.tflock"] },
    { Effect = "Allow", Action = "s3:DeleteObject", Resource = "${local.pilot}.tflock" },
    { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
    {
      Effect = "Allow", Resource = local.app_repo
      Action = ["ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:InitiateLayerUpload", "ecr:UploadLayerPart", "ecr:CompleteLayerUpload", "ecr:PutImage"]
    },
    { Effect = "Allow", Action = "ecs:RegisterTaskDefinition", Resource = local.app_tasks },
    # ECS does not support resource-level scoping for deregistration.
    { Effect = "Allow", Action = "ecs:DeregisterTaskDefinition", Resource = "*", Condition = { StringEquals = { "aws:RequestedRegion" = local.region } } },
    { Effect = "Allow", Action = ["ecs:TagResource", "ecs:UntagResource"], Resource = concat(local.app_tasks, [local.service]) },
    { Effect = "Allow", Action = "ecs:UpdateService", Resource = local.service },
    {
      Effect    = "Allow", Action = "ecs:RunTask", Resource = local.migration
      Condition = { ArnEquals = { "ecs:cluster" = format(local.arn, "ecs", "cluster/${local.cluster}") } }
    },
    { Effect = "Allow", Action = "ecs:DescribeTasks", Resource = format(local.arn, "ecs", "task/${local.cluster}/*") },
    { Effect = "Allow", Action = "iam:PassRole", Resource = local.ecs_roles, Condition = { StringEquals = { "iam:PassedToService" = "ecs-tasks.amazonaws.com" } } },
  ]) })
}

resource "aws_iam_role" "plan" {
  name                 = "earsburning-tf-plan"
  assume_role_policy   = local.trust.plan
  max_session_duration = 3600
}

resource "aws_iam_role_policy" "plan" {
  name = "plan-read-only"
  role = aws_iam_role.plan.id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat(local.preview_release_reads, local.release_reads, local.plan_reads, local.project_reads, local.standing_reads, [
    local.state_list.plan,
    { Effect = "Allow", Action = "s3:GetObject", Resource = [local.pilot, local.standing] },
  ]) })
}

# GitHub environments and the variables the workflows read.
resource "github_repository_environment" "production" {
  repository          = local.repo
  environment         = "production"
  prevent_self_review = true
  can_admins_bypass   = false
  reviewers { users = var.production_reviewer_ids }
  deployment_branch_policy {
    protected_branches     = false
    custom_branch_policies = true
  }
}
resource "github_repository_environment_deployment_policy" "production_main" {
  repository     = local.repo
  environment    = github_repository_environment.production.environment
  branch_pattern = "main"
}
resource "github_actions_environment_variable" "production" {
  for_each = {
    PROD_DEPLOY_ROLE_ARN = aws_iam_role.deploy.arn
    PROD_STATE_BUCKET    = var.state_bucket
  }
  repository    = local.repo
  environment   = github_repository_environment.production.environment
  variable_name = each.key
  value         = each.value
}
resource "github_actions_variable" "plan" {
  for_each = {
    TF_PLAN_ROLE_ARN              = aws_iam_role.plan.arn
    TF_PLAN_PILOT_STATE_BUCKET    = var.state_bucket
    TF_PLAN_STANDING_STATE_BUCKET = var.state_bucket
  }
  repository    = local.repo
  variable_name = each.key
  value         = each.value
}

output "deploy_role_arn" { value = aws_iam_role.deploy.arn }
output "plan_role_arn" { value = aws_iam_role.plan.arn }
