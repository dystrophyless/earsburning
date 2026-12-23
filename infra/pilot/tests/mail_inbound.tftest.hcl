mock_provider "aws" {}
mock_provider "aws" { alias = "us_east_1" }

mock_provider "archive" {}

variables {
  app_release         = "0123456789ab"
  enable_https        = false
  db_password         = join("-", ["terraform", "mock", "only"])
  db_password_version = 1
}

run "inbound_apex_records" {
  command = plan

  plan_options {
    target = [
      aws_route53_record.mail_inbound_mx,
      aws_route53_record.mail_inbound_spf,
    ]
  }

  assert {
    condition = (
      aws_route53_record.mail_inbound_mx.name == "earsburning.app" &&
      aws_route53_record.mail_inbound_mx.type == "MX" &&
      aws_route53_record.mail_inbound_mx.ttl == 300 &&
      aws_route53_record.mail_inbound_mx.records == toset(["10 mx1.improvmx.com", "20 mx2.improvmx.com"])
    )
    error_message = "The apex MX record must point at both ImprovMX servers."
  }

  assert {
    condition = (
      aws_route53_record.mail_inbound_spf.name == "earsburning.app" &&
      aws_route53_record.mail_inbound_spf.type == "TXT" &&
      aws_route53_record.mail_inbound_spf.ttl == 300 &&
      aws_route53_record.mail_inbound_spf.records == toset(["v=spf1 include:spf.improvmx.com ~all"])
    )
    error_message = "The apex TXT record must hold only the ImprovMX SPF value."
  }
}

run "sending_records_are_unchanged" {
  command = plan

  plan_options {
    target = [
      aws_route53_record.mail_send,
      aws_route53_record.mail_dkim,
      aws_route53_record.mail_dmarc,
    ]
  }

  assert {
    condition = (
      length(aws_route53_record.mail_send) == 2 &&
      aws_route53_record.mail_send["send"].name == "send.earsburning.app" &&
      aws_route53_record.mail_send["send"].type == "CNAME" &&
      aws_route53_record.mail_send["send"].records == toset(["send.forge.rmta.net"]) &&
      aws_route53_record.mail_send["rsend"].name == "rsend.earsburning.app" &&
      aws_route53_record.mail_send["rsend"].type == "CNAME" &&
      aws_route53_record.mail_send["rsend"].records == toset(["rsend-euw1.forge.rmta.net"])
    )
    error_message = "The send and rsend CNAME records must not change."
  }

  assert {
    condition     = aws_route53_record.mail_dkim[0].name == "resend._domainkey.earsburning.app"
    error_message = "The DKIM record name must not change."
  }

  assert {
    condition = (
      aws_route53_record.mail_dmarc.name == "_dmarc.earsburning.app" &&
      aws_route53_record.mail_dmarc.records == toset(["v=DMARC1; p=none; adkim=r; aspf=r"])
    )
    error_message = "The DMARC record must not change."
  }
}
