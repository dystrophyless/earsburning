# ADR 0008. Detect production outages with an external Route 53 probe alarmed in us-east-1

Status: Proposed. Issue #285.

## Context
Stopping the only production app task in the 18 December 2026 drill (#207) produced no page. `earsburning-prod-down` evaluates the ALB `HealthyHostCount` metric, which is published only at one-minute resolution. An isolated missing sample did not change the alarm state. The owner set a goal of a Telegram ALARM within two minutes of a task stop, measured by a real drill, with added monitoring under about $3 a month. The production stack runs in eu-central-1, and the Telegram relay is a Lambda there. The required check runs `terraform test` with mocked providers and no AWS credentials.

## Decision
- Add a Route 53 HTTPS health check of `https://app.earsburning.app/healthz` with a 10-second interval and a failure threshold of 3.
- Alarm on its `HealthCheckStatus` metric in us-east-1 (the only region where Route 53 publishes it), with missing data treated as breaching.
- Notify through a us-east-1 SNS topic subscribed cross-region to the existing eu-central-1 relay Lambda.
- Keep everything in the `infra/pilot` root through an aliased `aws.us_east_1` provider. Gate it on the app being enabled.
- Give every tftest file a matching aliased `mock_provider`.
- Keep `earsburning-prod-down` unchanged as a second, internal signal.

## Alternatives
- **CloudWatch Synthetics canary.** The minimum interval is one minute, it costs about $50 a month at that rate, and it is slower to detect.
- **Retuning only the ALB alarm.** ALB metrics have no sub-minute resolution, so the observed gap remains.
- **A separate Terraform root for the us-east-1 resources.** It avoids touching test files, but adds a second state and apply step outside CI validation, and it puts production monitoring in an unexpected place.

## Consequences
- Detection now covers the public path (DNS, TLS, ALB, task) from outside AWS's internal metrics.
- The pilot root manages resources in two regions.
- Every `.tftest.hcl` file under `infra/pilot/tests/` must declare `mock_provider "aws" { alias = "us_east_1" }`, or `terraform test` tries real credentials and fails the required check. Any parallel or later Issue adding such a file must rebase onto this change and add the line. The PR description for #285 states this.
- The first apply can send a false ALARM followed by OK while the new health check has no data. Apply off-peak.
- The relay waits for the on-call reply (20-second read timeout) before posting, so the Telegram receipt can trail the ALARM by up to that time, inside the two-minute budget.
- The AI On-Call Responder looks up alarms in eu-central-1, so its summary for this alarm may be thinner until it learns the region.
- The two-minute objective remains a claim until a real drill records the alarm and Telegram receipt times.
- About $2.60 a month extra.

