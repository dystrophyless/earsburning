data "aws_availability_zones" "available" {
  state = "available"

  filter {
    name   = "zone-type"
    values = ["availability-zone"]
  }
}

locals {
  azs = slice(sort(data.aws_availability_zones.available.names), 0, 2)
  interface_services = toset([
    "ecr.api", "ecr.dkr", "logs", "monitoring", "xray", "sqs", "secretsmanager", "sts",
  ])

  vpc_id       = aws_vpc.stand.id
  subnets      = [for subnet in aws_subnet.private : subnet.id]
  sg           = { for name, group in aws_security_group.stand : name => group.id }
  endpoint_ids = [for endpoint in aws_vpc_endpoint.interface : endpoint.id]
}

resource "aws_vpc" "stand" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = { Name = "eb-loadtest" }
}

resource "aws_subnet" "private" {
  count = 2

  vpc_id                  = local.vpc_id
  availability_zone       = local.azs[count.index]
  cidr_block              = cidrsubnet(var.vpc_cidr, 1, count.index)
  map_public_ip_on_launch = false

  tags = { Name = "eb-loadtest-private-${count.index + 1}" }
}

resource "aws_route_table" "private" {
  vpc_id = local.vpc_id

  tags = { Name = "eb-loadtest-private" }
}

resource "aws_route_table_association" "private" {
  count = 2

  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private.id
}

resource "aws_security_group" "stand" {
  for_each = toset(["app", "alb", "generator", "oneoff", "db", "endpoints"])

  name        = "eb-loadtest-${each.key}"
  description = "Load-test stand ${each.key}"
  vpc_id      = local.vpc_id
}

locals {
  task_groups = toset(["app", "generator", "oneoff"])

  connections = merge(
    {
      generator_to_alb = { source = "generator", target = "alb", port = 443 }
      alb_to_app       = { source = "alb", target = "app", port = 8080 }
      app_to_db        = { source = "app", target = "db", port = 5432 }
      oneoff_to_db     = { source = "oneoff", target = "db", port = 5432 }
    },
    {
      for name in local.task_groups :
      "${name}_to_endpoints" => { source = name, target = "endpoints", port = 443 }
    },
  )
}

resource "aws_vpc_security_group_ingress_rule" "stand" {
  for_each = local.connections

  security_group_id            = local.sg[each.value.target]
  referenced_security_group_id = local.sg[each.value.source]
  ip_protocol                  = "tcp"
  from_port                    = each.value.port
  to_port                      = each.value.port
}

resource "aws_vpc_security_group_egress_rule" "stand" {
  for_each = local.connections

  security_group_id            = local.sg[each.value.source]
  referenced_security_group_id = local.sg[each.value.target]
  ip_protocol                  = "tcp"
  from_port                    = each.value.port
  to_port                      = each.value.port
}

resource "aws_vpc_security_group_egress_rule" "s3" {
  for_each = local.task_groups

  security_group_id = local.sg[each.key]
  prefix_list_id    = aws_vpc_endpoint.s3.prefix_list_id
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_endpoint" "interface" {
  for_each = local.interface_services

  vpc_id              = local.vpc_id
  service_name        = "com.amazonaws.eu-central-1.${each.key}"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = local.subnets
  security_group_ids  = [local.sg.endpoints]
  private_dns_enabled = true
}

resource "aws_vpc_endpoint" "s3" {
  vpc_id            = local.vpc_id
  service_name      = "com.amazonaws.eu-central-1.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.private.id]
}

resource "aws_route53_resolver_firewall_domain_list" "allowed" {
  name    = "eb-loadtest-allowed"
  domains = ["amazonaws.com", "*.amazonaws.com", "*.internal"]
}

resource "aws_route53_resolver_firewall_domain_list" "all" {
  name    = "eb-loadtest-all"
  domains = ["*"]
}

resource "aws_route53_resolver_firewall_rule_group" "stand" {
  name = "eb-loadtest"
}

resource "aws_route53_resolver_firewall_rule" "allow" {
  action                  = "ALLOW"
  firewall_domain_list_id = aws_route53_resolver_firewall_domain_list.allowed.id
  firewall_rule_group_id  = aws_route53_resolver_firewall_rule_group.stand.id
  name                    = "eb-loadtest-allow"
  priority                = 100
}

resource "aws_route53_resolver_firewall_rule" "block" {
  action                  = "BLOCK"
  block_response          = "NXDOMAIN"
  firewall_domain_list_id = aws_route53_resolver_firewall_domain_list.all.id
  firewall_rule_group_id  = aws_route53_resolver_firewall_rule_group.stand.id
  name                    = "eb-loadtest-block"
  priority                = 200
}

resource "aws_route53_resolver_firewall_rule_group_association" "stand" {
  firewall_rule_group_id = aws_route53_resolver_firewall_rule_group.stand.id
  name                   = "eb-loadtest"
  priority               = 100
  vpc_id                 = local.vpc_id

  depends_on = [
    aws_route53_resolver_firewall_rule.allow,
    aws_route53_resolver_firewall_rule.block,
  ]
}
