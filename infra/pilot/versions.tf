terraform {
  backend "s3" {
    key          = "pilot/terraform.tfstate"
    region       = "eu-central-1"
    encrypt      = true
    use_lockfile = true
  }
  required_version = ">= 1.11, < 2.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "2.7.1"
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
