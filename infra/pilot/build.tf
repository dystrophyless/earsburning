data "aws_caller_identity" "current" {}
resource "aws_ecr_repository" "pilot" {
  name                 = local.name
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
}
resource "aws_dynamodb_table" "pilot" {
  name         = local.name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"
  attribute {
    name = "pk"
    type = "S"
  }
  attribute {
    name = "sk"
    type = "S"
  }
  point_in_time_recovery { enabled = true }
  ttl {
    attribute_name = "expires"
    enabled        = true
  }
}
resource "aws_cloudwatch_log_group" "pilot" {
  name              = "/earsburning/pilot"
  retention_in_days = 14
}
resource "aws_s3_bucket" "source" {
  bucket_prefix = "earsburning-build-"
}
resource "aws_s3_bucket_public_access_block" "source" {
  bucket                  = aws_s3_bucket.source.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_object" "bundle" {
  bucket                 = aws_s3_bucket.source.id
  key                    = "build/${local.release}.zip"
  source                 = "${path.module}/bundle.zip"
  source_hash            = local.release
  server_side_encryption = "AES256"
}
locals {
  release = filesha256("${path.module}/bundle.zip")
  logs    = "${aws_cloudwatch_log_group.pilot.arn}:*"
}
resource "aws_iam_role" "builder" {
  name = "${local.name}-builder"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Action    = "sts:AssumeRole", Effect = "Allow", Principal = { Service = "codebuild.amazonaws.com" }
    Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
  }] })
}
resource "aws_iam_role_policy" "build" {
  role = aws_iam_role.builder.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["s3:GetObject", "s3:GetObjectVersion"], Resource = "${aws_s3_bucket.source.arn}/build/*" },
    { Effect = "Allow", Action = ["s3:GetBucketLocation", "s3:GetBucketAcl"], Resource = aws_s3_bucket.source.arn },
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = local.logs },
    { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
    { Effect = "Allow", Action = ["ecr:BatchCheckLayerAvailability", "ecr:CompleteLayerUpload", "ecr:InitiateLayerUpload", "ecr:PutImage", "ecr:UploadLayerPart"], Resource = aws_ecr_repository.pilot.arn }
  ] })
}
resource "aws_codebuild_project" "pilot" {
  name           = local.name
  service_role   = aws_iam_role.builder.arn
  build_timeout  = 12
  queued_timeout = 10
  artifacts { type = "NO_ARTIFACTS" }
  source {
    type     = "S3"
    location = "${aws_s3_bucket.source.id}/${aws_s3_object.bundle.key}"
  }
  environment {
    compute_type    = "BUILD_GENERAL1_SMALL"
    type            = "LINUX_CONTAINER"
    image           = "aws/codebuild/standard:7.0"
    privileged_mode = true
    environment_variable {
      name  = "REPO"
      value = aws_ecr_repository.pilot.repository_url
    }
    environment_variable {
      name  = "RELEASE"
      value = local.release
    }
  }
  logs_config {
    cloudwatch_logs {
      group_name  = aws_cloudwatch_log_group.pilot.name
      stream_name = "build"
    }
  }
  depends_on = [aws_iam_role_policy.build]
}
output "release" { value = local.release }
