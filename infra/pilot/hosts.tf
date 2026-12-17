# Production hosts on the shared ALB and mail authentication for the sign-in code sender (#194).
variable "obs_dashboard" {
  type        = string
  default     = "earsburning-prod"
  description = "CloudWatch dashboard that obs.earsburning.app opens after AWS sign-in."
}
variable "resend_region" {
  type        = string
  default     = "us-east-1"
  description = "Resend sending region; selects the feedback-smtp MX host for the send subdomain."
}
variable "resend_dkim_public_key" {
  type        = string
  default     = ""
  description = "Public DKIM value (p=...) shown by Resend for the domain. Empty skips the DKIM record."
}
variable "dmarc_rua" {
  type        = string
  default     = ""
  description = "Optional mailto: address for aggregate DMARC reports, for example mailto:dmarc@example.com."
}

locals {
  hosts = {
    app = "app.${local.domain}"
    api = "api.${local.domain}"
    obs = "obs.${local.domain}"
  }
  app_target    = local.app_on ? aws_lb_target_group.app.arn : aws_lb_target_group.web.arn
  obs_dashboard = "https://${data.aws_region.current.region}.console.aws.amazon.com/cloudwatch/home?region=${data.aws_region.current.region}#dashboards/dashboard/${var.obs_dashboard}"
  # Route 53 TXT strings are limited to 255 characters; long DKIM keys are split into quoted chunks.
  dkim  = join("\"\"", regexall(".{1,255}", trimspace(var.resend_dkim_public_key)))
  dmarc = join("; ", compact(["v=DMARC1", "p=quarantine", var.dmarc_rua == "" ? "" : "rua=${var.dmarc_rua}", "adkim=r", "aspf=r"]))
}

data "aws_region" "current" {}

resource "aws_route53_record" "hosts" {
  for_each = local.hosts
  zone_id  = aws_route53_zone.pilot.zone_id
  name     = each.value
  type     = "A"
  alias {
    name                   = aws_lb.pilot.dns_name
    zone_id                = aws_lb.pilot.zone_id
    evaluate_target_health = false
  }
}

# A separate SNI certificate keeps the issued apex certificate in place while the new names validate.
resource "aws_acm_certificate" "hosts" {
  domain_name               = local.hosts.app
  subject_alternative_names = [local.hosts.api, local.hosts.obs]
  validation_method         = "DNS"
  lifecycle { create_before_destroy = true }
}
resource "aws_route53_record" "hosts_validation" {
  for_each = { for d in aws_acm_certificate.hosts.domain_validation_options : d.domain_name => d }
  zone_id  = aws_route53_zone.pilot.zone_id
  name     = each.value.resource_record_name
  type     = each.value.resource_record_type
  records  = [each.value.resource_record_value]
  ttl      = 300
}
resource "aws_acm_certificate_validation" "hosts" {
  count                   = var.enable_https ? 1 : 0
  certificate_arn         = aws_acm_certificate.hosts.arn
  validation_record_fqdns = [for r in aws_route53_record.hosts_validation : r.fqdn]
}
resource "aws_lb_listener_certificate" "hosts" {
  count           = var.enable_https ? 1 : 0
  listener_arn    = aws_lb_listener.https[0].arn
  certificate_arn = aws_acm_certificate_validation.hosts[0].certificate_arn
}

# Frontend and API both reach the app service; the proxy serves the UI and /api paths.
resource "aws_lb_listener_rule" "app_hosts" {
  for_each     = var.enable_https ? { app = 30, api = 31 } : {}
  listener_arn = aws_lb_listener.https[0].arn
  priority     = each.value
  condition {
    host_header { values = [local.hosts[each.key]] }
  }
  action {
    type             = "forward"
    target_group_arn = local.app_target
  }
}

# The observability entry exposes no data itself. It hands the browser to the CloudWatch console,
# which requires an IAM sign-in before any dashboard, metric, log or trace is shown. ALB redirects
# cannot carry the console's #fragment, so a fixed page forwards instead.
resource "aws_lb_listener_rule" "obs" {
  count        = var.enable_https ? 1 : 0
  listener_arn = aws_lb_listener.https[0].arn
  priority     = 32
  condition {
    host_header { values = [local.hosts.obs] }
  }
  action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/html"
      status_code  = "200"
      message_body = "<!doctype html><meta charset=utf-8><meta name=robots content=noindex><meta http-equiv=refresh content=\"0;url=${local.obs_dashboard}\"><title>earsburning observability</title><p>AWS sign-in required. <a href=\"${local.obs_dashboard}\">Open the dashboard</a>."
    }
  }
}

# Resend sends from the send subdomain through Amazon SES (bounce MX and SPF) and signs with DKIM on the apex.
resource "aws_route53_record" "mail_mx" {
  zone_id = aws_route53_zone.pilot.zone_id
  name    = "send.${local.domain}"
  type    = "MX"
  ttl     = 3600
  records = ["10 feedback-smtp.${var.resend_region}.amazonses.com"]
}
resource "aws_route53_record" "mail_spf" {
  zone_id = aws_route53_zone.pilot.zone_id
  name    = "send.${local.domain}"
  type    = "TXT"
  ttl     = 3600
  records = ["v=spf1 include:amazonses.com ~all"]
}
resource "aws_route53_record" "mail_dkim" {
  count   = trimspace(var.resend_dkim_public_key) == "" ? 0 : 1
  zone_id = aws_route53_zone.pilot.zone_id
  name    = "resend._domainkey.${local.domain}"
  type    = "TXT"
  ttl     = 3600
  records = [local.dkim]
}
resource "aws_route53_record" "mail_dmarc" {
  zone_id = aws_route53_zone.pilot.zone_id
  name    = "_dmarc.${local.domain}"
  type    = "TXT"
  ttl     = 3600
  records = [local.dmarc]
}

output "hosts" { value = values(local.hosts) }
