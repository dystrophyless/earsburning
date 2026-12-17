terraform {
  required_version = ">= 1.11, < 2.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
  }
}
provider "aws" {
  region = "eu-central-1"
  default_tags {
    tags = {
      Project = "earsburning"
      Issue   = "36"
      Stage   = "pilot"
    }
  }
}

resource "aws_s3_bucket" "state" {
  bucket_prefix = "earsburning-pilot-state-"
  lifecycle { prevent_destroy = true }
}
resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration { status = "Enabled" }
}
output "bucket" { value = aws_s3_bucket.state.id }
