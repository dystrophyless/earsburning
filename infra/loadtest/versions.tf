terraform {
  required_version = ">= 1.11, < 2.0"

  backend "s3" {
    key          = "loadtest/terraform.tfstate"
    region       = "eu-central-1"
    encrypt      = true
    use_lockfile = true
  }

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "2.7.1"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "4.1.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "3.7.2"
    }
    time = {
      source  = "hashicorp/time"
      version = "0.13.1"
    }
  }
}

locals {
  stand_tags = {
    Project = "earsburning"
    Issue   = "287"
    Stage   = "loadtest"
    Stand   = "eb-loadtest"
  }
}

provider "aws" {
  region = "eu-central-1"

  default_tags {
    tags = local.stand_tags
  }
}
