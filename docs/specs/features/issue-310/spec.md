## Goal

The team running earsburning production learns about a complete outage of the app host (`app.earsburning.app`) quickly enough to act while users are still affected. Today the external probe raises its Telegram alarm 186.6 s after the fault, which in the 2026-12-20 drill was after the site had already recovered. When this work is done, a full outage produces a Telegram ALARM within 120 s of the fault, and recovery produces an OK message that does not claim a current failure. A detector outside the app's own infrastructure provides the signal, running every 10 s from a scheduled probe in us-east-1. It replaces the slow Route 53 health-check alarm and adds no new secret.

## Acceptance criteria

- [ ] A complete outage of the app host raises an alert in Telegram within 120 s of the fault, measured by a repeated task-kill drill with the result recorded here.
- [ ] The detector stays outside the app's own infrastructure (an external probe or equivalent), with no new secret.
- [ ] A recovered site produces an OK message whose text does not claim a current failure.
- [ ] No false ALARM during a normal rolling deploy, shown by one release after the change.
- [ ] Existing alarms and their Telegram format stay unchanged; Terraform tests cover the new or changed detector.
- [ ] A complete outage means every running app task is stopped. Each drill run holds that outage for at least 180 s.
- [ ] Two drill runs are recorded in Issue #310. For each run the record gives the stop time, the Telegram ALARM receipt time and the difference, and each difference is at most 120 s.
- [ ] The probe requests `https://app.earsburning.app/healthz` every 10 s from us-east-1 with a 5 s timeout. It counts a timeout, a connection error or a non-2xx response as a failed probe.
- [ ] Three consecutive 10-second slots in which every probe failed raise ALARM through the existing alert topic and Telegram relay.
- [ ] A single failed probe, or failed probes in fewer than three consecutive 10-second slots, does not raise ALARM. Unit or Terraform tests show this.
- [ ] If the probe stops reporting, the missing data counts as a failure and raises ALARM.
- [ ] Neither the new alarm's description nor its OK message says that a failure is happening now. Its ALARM message still states that the app host is unreachable.
- [ ] The Telegram message for the new alarm uses the existing relay format, including the AI on-call summary when one is available.
- [ ] The slow Route 53 health check and the `earsburning-prod-unreachable` alarm based on it are removed only after the new detector is live. The other alarms (`earsburning-prod-down`, `earsburning-prod-5xx`, `earsburning-prod-p95-latency` and the rest) and their Telegram format stay unchanged.
- [ ] Terraform tests check the new alarm's 10-second period, its three-of-three threshold, missing data treated as breaching, and both ALARM and OK actions targeting the existing alert path.
- [ ] Unit tests cover the probe's result classification: success, non-2xx, timeout and connection error.
- [ ] The new detector costs at most $10 per month. The estimate is documented and itemized: alarm, metric, metric writes and probe compute.
- [ ] The chaos-drill and runbook documentation describe the new detector, the full-outage drill procedure and how to record the Telegram receipt time.

## Out of scope

- Detecting partial degradation such as slow responses, elevated 5xx or failures of a single dependency. The existing alarms cover these.
- Monitoring hosts other than `app.earsburning.app`.
- Changing the Telegram relay's message format or the AI on-call responder's behaviour.
- Sending the AI on-call summary as a separate follow-up message.
- Third-party uptime services and CloudWatch Synthetics canaries.
- Multi-region probing or probe-location voting.
- Automatic remediation or restart on outage.
- Changes to app capacity, autoscaling or deployment settings.

## Constraints

- Owner decisions: the detector is a scheduled probe in us-east-1. It writes a high-resolution metric, alarms on 10-second periods and uses the existing SNS topic and Telegram relay.
- No new secret anywhere, including no Telegram credential outside the existing secret. The probe runs with least-privilege permissions: it may only write its own metric and its own logs.
- The probe reads only the public `/healthz` endpoint. It sends no credentials and no user data.
- Criterion 5 was kept verbatim from the Issue. Its "existing alarms" means the alarms that remain after the replacement. Criterion 14 explicitly supersedes it for the Route 53 health check and `earsburning-prod-unreachable`.
- Replacement order: the new detector must be applied and live before the slow Route 53 alarm is removed, so production is never left without an outage alarm.
- Drills run only in an announced window, follow the existing confirmation flow of the chaos-drill entry point, and always restore the service afterwards, including when a check fails.
- Cost ceiling: $10 per month for the new detector, which offsets the removed health check.
- The 120 s budget includes the relay's existing on-call wait of up to 20 s.
- Repository conventions apply: Terraform tests in the existing `infra/pilot` test setup, documentation in English, and no member account names in any repository text.
