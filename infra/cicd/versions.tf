terraform {
  backend "s3" {
    key          = "cicd/terraform.tfstate"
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
    github = {
      source  = "integrations/github"
      version = "6.13.0"
    }
  }
}
provider "aws" {
  region = "eu-central-1"
  default_tags {
    tags = {
      Project = "earsburning"
      Issue   = "206"
      Stage   = "production"
    }
  }
}
# Reads GITHUB_TOKEN from the environment. The administrator token needs repository administration.
provider "github" {
  owner = "dystrophyless"
}
