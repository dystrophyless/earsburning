variable "enable_https" {
  type        = bool
  default     = true
  description = "Enable after DNS delegation and ACM validation."
}

resource "aws_security_group" "alb" {
  name   = "${local.name}-alb"
  vpc_id = data.aws_vpc.default.id
}
resource "aws_security_group" "web" {
  name   = "${local.name}-web"
  vpc_id = data.aws_vpc.default.id
}
resource "aws_vpc_security_group_ingress_rule" "public" {
  for_each          = toset(["80", "443"])
  security_group_id = aws_security_group.alb.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = tonumber(each.value)
  to_port           = tonumber(each.value)
}
resource "aws_vpc_security_group_egress_rule" "forward" {
  security_group_id            = aws_security_group.alb.id
  referenced_security_group_id = aws_security_group.web.id
  ip_protocol                  = "tcp"
  from_port                    = 8766
  to_port                      = 8766
}
resource "aws_vpc_security_group_egress_rule" "forward_app" {
  security_group_id            = aws_security_group.alb.id
  referenced_security_group_id = aws_security_group.app.id
  ip_protocol                  = "tcp"
  from_port                    = 8080
  to_port                      = 8080
}
resource "aws_vpc_security_group_ingress_rule" "proxy" {
  security_group_id            = aws_security_group.web.id
  referenced_security_group_id = aws_security_group.alb.id
  ip_protocol                  = "tcp"
  from_port                    = 8766
  to_port                      = 8766
}
resource "aws_vpc_security_group_egress_rule" "apis" {
  security_group_id = aws_security_group.web.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}
resource "aws_lb" "pilot" {
  name                       = local.name
  load_balancer_type         = "application"
  drop_invalid_header_fields = true
  security_groups            = [aws_security_group.alb.id]
  subnets                    = local.subnets
}
resource "aws_lb_target_group" "web" {
  name                 = local.name
  port                 = 8766
  protocol             = "HTTP"
  target_type          = "ip"
  deregistration_delay = 15
  vpc_id               = data.aws_vpc.default.id
  health_check {
    path                = "/healthz"
    interval            = 15
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
}
resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.pilot.arn
  port              = 80
  protocol          = "HTTP"
  # Keep the requested host so app, api and obs upgrade in place; www then redirects to the apex.
  default_action {
    type = "redirect"
    redirect {
      port        = "443"
      protocol    = "HTTPS"
      status_code = "HTTP_301"
    }
  }
}
# Associate the target group before delegating the domain. Only health is exposed directly on the temporary ALB hostname.
resource "aws_lb_listener_rule" "probe" {
  count        = var.enable_https ? 0 : 1
  listener_arn = aws_lb_listener.http.arn
  priority     = 10
  condition {
    host_header { values = [aws_lb.pilot.dns_name] }
  }
  condition {
    path_pattern { values = ["/healthz"] }
  }
  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.web.arn
  }
}
resource "aws_route53_record" "web" {
  for_each = toset([local.domain, "www.${local.domain}"])
  zone_id  = aws_route53_zone.pilot.zone_id
  name     = each.value
  type     = "A"
  alias {
    name                   = aws_lb.pilot.dns_name
    zone_id                = aws_lb.pilot.zone_id
    evaluate_target_health = false
  }
}
resource "aws_acm_certificate_validation" "pilot" {
  count                   = var.enable_https ? 1 : 0
  certificate_arn         = aws_acm_certificate.pilot.arn
  validation_record_fqdns = [for r in aws_route53_record.validation : r.fqdn]
}
resource "aws_lb_listener" "https" {
  count             = var.enable_https ? 1 : 0
  load_balancer_arn = aws_lb.pilot.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-Res-2021-06"
  certificate_arn   = aws_acm_certificate_validation.pilot[0].certificate_arn
  # HSTS on every host, including ALB redirects and fixed responses (#194).
  routing_http_response_strict_transport_security_header_value = "max-age=31536000"
  default_action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      status_code  = "404"
    }
  }
}
resource "aws_lb_listener_rule" "www" {
  count        = var.enable_https ? 1 : 0
  listener_arn = aws_lb_listener.https[0].arn
  priority     = 20
  condition {
    host_header { values = ["www.${local.domain}"] }
  }
  action {
    type = "redirect"
    redirect {
      host        = local.domain
      port        = "443"
      protocol    = "HTTPS"
      status_code = "HTTP_301"
    }
  }
}
# The landing and its pilot endpoints stay on the pilot service (#189).
resource "aws_lb_listener_rule" "landing" {
  count        = var.enable_https ? 1 : 0
  listener_arn = aws_lb_listener.https[0].arn
  priority     = 5
  condition {
    host_header { values = [local.domain] }
  }
  condition {
    path_pattern { values = ["/", "/index.html", "/events/*", "/healthz"] }
  }
  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.web.arn
  }
}
# Every other path goes to the earsburning app once a release exists (app.tf).
resource "aws_lb_listener_rule" "web" {
  count        = var.enable_https ? 1 : 0
  listener_arn = aws_lb_listener.https[0].arn
  priority     = 10
  condition {
    host_header { values = [local.domain] }
  }
  action {
    type             = "forward"
    target_group_arn = local.app_on ? aws_lb_target_group.app.arn : aws_lb_target_group.web.arn
  }
}
output "load_balancer" { value = aws_lb.pilot.dns_name }
