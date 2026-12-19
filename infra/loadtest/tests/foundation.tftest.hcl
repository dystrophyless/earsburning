mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = {
      names = ["eu-central-1a", "eu-central-1b", "eu-central-1c"]
    }
  }
}

mock_provider "archive" {}
mock_provider "random" {}
mock_provider "time" {}
mock_provider "tls" {}

variables {
  budget_alert_email = "operator@example.invalid"
}

run "foundation_plan" {
  command = plan

  assert {
    condition = (
      length(aws_subnet.private) == 2 &&
      length(distinct(aws_subnet.private[*].availability_zone)) == 2 &&
      alltrue([for subnet in aws_subnet.private : !subnet.map_public_ip_on_launch]) &&
      length(aws_route_table_association.private) == 2
    )
    error_message = "The stand must have two private subnets in distinct availability zones."
  }

  # Terraform test expressions cannot enumerate undeclared resource types.
  assert {
    condition = alltrue([
      for source in fileset(path.module, "*.tf") :
      length(regexall("(?m)^\\s*resource\\s+\"aws_(internet_gateway|nat_gateway|egress_only_internet_gateway)\"", file("${path.module}/${source}"))) == 0 &&
      length(regexall("(?m)^\\s*(cidr_block|destination_cidr_block|ipv6_cidr_block|destination_ipv6_cidr_block)\\s*=\\s*\"(0\\.0\\.0\\.0/0|::/0)\"", file("${path.module}/${source}"))) == 0
    ])
    error_message = "The stand must have no internet gateway, NAT gateway or public default route."
  }

  assert {
    condition = (
      toset(keys(aws_vpc_endpoint.interface)) == toset(["ecr.api", "ecr.dkr", "logs", "monitoring", "xray", "sqs", "secretsmanager", "sts"]) &&
      alltrue([for endpoint in aws_vpc_endpoint.interface : endpoint.vpc_endpoint_type == "Interface" && endpoint.private_dns_enabled]) &&
      aws_vpc_endpoint.s3.vpc_endpoint_type == "Gateway"
    )
    error_message = "The stand must use the eight private DNS interface endpoints and the S3 gateway."
  }

  assert {
    condition = (
      contains(aws_route53_resolver_firewall_domain_list.allowed.domains, "*.amazonaws.com") &&
      contains(aws_route53_resolver_firewall_domain_list.allowed.domains, "*.internal") &&
      toset(aws_route53_resolver_firewall_domain_list.all.domains) == toset(["*"]) &&
      aws_route53_resolver_firewall_rule.allow.action == "ALLOW" &&
      aws_route53_resolver_firewall_rule.allow.priority < aws_route53_resolver_firewall_rule.block.priority &&
      aws_route53_resolver_firewall_rule.block.action == "BLOCK" &&
      aws_route53_resolver_firewall_rule.block.block_response == "NXDOMAIN"
    )
    error_message = "The DNS Firewall must allow AWS and internal DNS before blocking all other queries with NXDOMAIN."
  }

  assert {
    condition = (
      toset([for connection in local.connections : connection.source if connection.target == "db"]) == toset(["app", "oneoff"]) &&
      alltrue([
        for name, rule in aws_vpc_security_group_ingress_rule.stand :
        rule.ip_protocol == "tcp" && rule.from_port == 5432 && rule.to_port == 5432
        if local.connections[name].target == "db"
      ])
    )
    error_message = "Only the app and one-off security groups may reach PostgreSQL on port 5432."
  }

  assert {
    condition     = local.stand_tags.Stand == "eb-loadtest"
    error_message = "The AWS provider default tags must include Stand=eb-loadtest."
  }

  assert {
    condition = (
      toset(keys(output.stand_config)) == toset([
        "createdAt", "expiresAt", "finalCleanupAt", "lifetimeHours", "finalCleanupHours",
        "appMinTasks", "appMaxTasks", "generatorMaxTasks", "dbInstanceClass", "azCount", "endpointCount", "sizes",
      ]) &&
      toset(keys(output.stand_config.sizes)) == toset([
        "appTaskCpu", "appTaskMemory", "protocolCpu", "protocolMemory", "browserCpu", "browserMemory", "oneoffCpu", "oneoffMemory",
      ]) &&
      output.stand_config.azCount == 2 &&
      output.stand_config.endpointCount == 8
    )
    error_message = "stand_config must expose exactly the fields and network counts used by the runner."
  }
}

run "cidr_outside_private_range" {
  command = plan

  variables {
    vpc_cidr = "172.32.0.0/16"
  }

  expect_failures = [var.vpc_cidr]
}

run "cidr_spans_outside_private_range" {
  command = plan

  variables {
    vpc_cidr = "172.16.0.0/11"
  }

  expect_failures = [var.vpc_cidr]
}

run "tag_is_not_digest" {
  command = plan

  variables {
    app_digest = "latest"
  }

  expect_failures = [var.app_digest]
}

run "empty_digest_is_rejected" {
  command = plan

  variables {
    proxy_stand_digest = ""
  }

  expect_failures = [var.proxy_stand_digest]
}

run "compute_requires_all_digests" {
  command = plan

  variables {
    deploy_compute = true
  }

  expect_failures = [var.deploy_compute]
}

run "cleanup_window_above_maximum" {
  command = plan

  variables {
    final_cleanup_hours = 49
  }

  expect_failures = [var.final_cleanup_hours]
}
