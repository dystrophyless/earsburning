History: describes the retired AWS setup. Current guide: [server.md](server.md).

# 01. Replacement succeeded but the outage alarm missed the drill

On 18 December 2026 the operator stopped the sole production app task in a controlled test (#207). The drill observed a healthy replacement 100 seconds after injection. The team cannot infer exact client downtime or failed request counts from the control plane alone.

## Timeline (UTC)

| Time | Observation |
| --- | --- |
| 17:46:43.819 | Separate synthetic 5xx test entered ALARM. SNS action succeeded at 17:46:43.863. |
| 17:46:55.894 | On-call Lambda REPORT. The alerts Lambda reported completion at 17:46:56.377. CloudWatch recorded zero relay errors in the 17:46 and 17:47 buckets. Telegram receipt time and summary contents still need confirmation. |
| 17:46:59 | Drill issued StopTask. |
| 17:47:30 | ECS deregistered the previous target. |
| 17:47:31 | ECS started the replacement. |
| 17:48:09 | ECS registered one target. |
| 17:48:38 | ECS reported steady state. |
| 17:48:39 | Drill confirmed recovery. No prod-down ALARM or recovery notification was observed. |

## Detection gap

The [CloudWatch export](healthy-targets.csv) contains no sample at 17:47. All returned minima were one. The alarm evaluates one-minute minima below one and treats missing data as breaching. The history shows no state transition during the drill. An isolated gap surrounded by healthy points did not produce a page in this run. The synthetic 5xx notification tests a different alarm.

## Follow-up for Platform

Add an independent external health probe with a shorter interval and alert on consecutive failures. Repeat the drill with timestamped probe responses and Telegram receipts, then check the two-minute objective. Review a two-task minimum against the cost budget before changing baseline capacity.

## Follow-up status (#285)

The external Route 53 health probe and the CloudWatch alarm `earsburning-prod-unreachable` are implemented in Terraform. The production `terraform apply` and verification drill are pending.

The detection gap stays open until a real task-kill drill records both the ALARM time and the Telegram ALARM receipt time and verifies receipt within two minutes of the task stop. Use the [production drill checklist](chaos-drills.md#production-drill-checklist) to record both times.

The AI On-Call region lookup is a known follow-up. It looks up alarms in `eu-central-1`, while the probe alarm lives in `us-east-1`, so the reply may have less alarm context.
