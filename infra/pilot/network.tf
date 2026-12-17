data "aws_vpc" "default" { default = true }
data "aws_subnets" "available" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
  filter {
    name   = "default-for-az"
    values = ["true"]
  }
}
locals {
  domain  = "earsburning.app"
  name    = "earsburning-pilot"
  subnets = slice(sort(data.aws_subnets.available.ids), 0, 2)
}
resource "aws_route53_zone" "pilot" {
  name    = local.domain
  comment = "earsburning pilot #36"
}
resource "aws_acm_certificate" "pilot" {
  domain_name               = local.domain
  subject_alternative_names = ["www.${local.domain}"]
  validation_method         = "DNS"
  lifecycle { create_before_destroy = true }
}
resource "aws_route53_record" "validation" {
  for_each = { for d in aws_acm_certificate.pilot.domain_validation_options : d.domain_name => d }
  zone_id  = aws_route53_zone.pilot.zone_id
  name     = each.value.resource_record_name
  type     = each.value.resource_record_type
  records  = [each.value.resource_record_value]
  ttl      = 300
}
output "name_servers" { value = aws_route53_zone.pilot.name_servers }
output "validation" { value = { for r in aws_route53_record.validation : r.name => r.records } }
