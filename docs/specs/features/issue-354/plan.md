UI: none

# Plan: keep the production 5xx rate between 0 and 100% (#354)

## Approach

**Rate definition.** `RequestCount` leaves out requests the load balancer rejects before choosing a target, but includes its 502 and 504 failures. Adding load-balancer 5xx to it would therefore give 50% for a total 502 outage. Build the denominator from response codes instead:

- **failed** = `t5 + e5`
- **handled** = `t2 + t3 + t4 + t5 + e5`
- **rate** = `100 * failed / handled`, or 0 when `handled` is 0

`t2` to `t5` are `HTTPCode_Target_{2,3,4,5}XX_Count` for the app target group. `e5` is `HTTPCode_ELB_5XX_Count` for the whole load balancer. Target codes and load-balancer codes never overlap, so each request counts once and `failed <= handled`.

**Single source.** The alarm and the dashboard graph both read one expression and one input map in Terraform. The offline check evaluates that same expression text.

**Replay.** Export the 21 Dec one-minute metrics and let CloudWatch evaluate the new expression over them with `get-metric-data`. This is read-only. It checks the expression syntax and its behaviour on real gaps, which `terraform validate` cannot do.

## Shared interfaces

In `infra/pilot/observability.tf`, in a `locals` block:

```hcl
error_rate_expression = "100*SUM([FILL(t5,0),FILL(e5,0)])/IF(SUM([FILL(t2,0),FILL(t3,0),FILL(t4,0),FILL(t5,0),FILL(e5,0)])>0, SUM([FILL(t2,0),FILL(t3,0),FILL(t4,0),FILL(t5,0),FILL(e5,0)]), 1)"
error_rate_label      = "5xx % of handled requests"
app_dims              = { LoadBalancer = local.alb_dim, TargetGroup = local.app_tg_dim }
error_rate_inputs = {
  t2 = { name = "HTTPCode_Target_2XX_Count", dims = local.app_dims, label = "target 2xx", visible = false }
  t3 = { name = "HTTPCode_Target_3XX_Count", dims = local.app_dims, label = "target 3xx", visible = false }
  t4 = { name = "HTTPCode_Target_4XX_Count", dims = local.app_dims, label = "target 4xx", visible = false }
  t5 = { name = "HTTPCode_Target_5XX_Count", dims = local.app_dims, label = "target 5xx", visible = true }
  e5 = { name = "HTTPCode_ELB_5XX_Count", dims = { LoadBalancer = local.alb_dim }, label = "ALB 5xx", visible = true }
}
```

- **Alarm `errors`:** the `rate` query uses the expression and label. The dynamic `metric_query` iterates over `error_rate_inputs` with period 60 and stat `Sum`. The `RequestCount` input is removed. Name, threshold, periods, missing-data handling and actions stay as they are.
- **Alarm description:** `More than 5% of handled requests (app responses plus load-balancer 5xx) failed with 5xx for 2 consecutive minutes.`
- **Dashboard "5xx" widget:** builds its metric rows from `error_rate_inputs`, using the same ids, then adds the shared expression as `rate` on the right axis. The separate "Requests per minute" widget still uses `RequestCount`.

**Replay record** `docs/infra/5xx-replay-2026-12-21.csv`, one row per minute:

`timestamp_utc,HTTPCode_Target_2XX_Count,HTTPCode_Target_3XX_Count,HTTPCode_Target_4XX_Count,HTTPCode_Target_5XX_Count,HTTPCode_ELB_5XX_Count,RequestCount,old_rate_pct,new_rate_pct`

- An empty cell means CloudWatch returned no data point.
- `old_rate_pct` and `new_rate_pct` are the values CloudWatch computed, not values calculated locally.
- `RequestCount` is kept only to reproduce the old rate.

**Error behaviour.** No handled requests gives 0. A period with no data for any input anywhere in the queried range produces no point, and the alarm treats it as not breaching.

## Files to change

| File | Change and reason |
| --- | --- |
| `infra/pilot/observability.tf` | Shared locals, alarm queries and description, dashboard widget. Add a short comment on why `RequestCount` is not the denominator. |
| `infra/pilot/test_error_rate.py` (new) | Offline check, standard library only. |
| `.github/workflows/agent-checks.yml` | Add the new test to the `infra/pilot` unittest step. CI lists these files one by one, so it would not run otherwise. |
| `docs/infra/RUNBOOKS.md` | Update the Errors row. Add the definition and the accepted limitation: load-balancer 5xx for other sites on the shared load balancer also count. |
| `docs/infra/5xx-replay-2026-12-21.csv` (new) | Exported metrics and CloudWatch results. |
| `docs/infra/5xx-replay-2026-12-21.md` (new) | Query window, commands without account identifiers, results and conclusion. |

The relay and on-call Lambdas need no change. Telegram shows the alarm description, and the on-call evidence shows the metric label.

## Replay procedure

Do this first, because the data is expected to expire around 5 Jan 2027.

1. Using read-only AWS access in `eu-central-1`, find the full-outage minutes. Search 20 Dec 19:00 to 22 Dec 00:00 UTC, which covers 21 Dec in both UTC and local time. Use `HTTPCode_ELB_5XX_Count` and, if still available, the alarm history of `earsburning-prod-5xx`.
2. Run `get-metric-data` with period 60 for the raw metrics, the old expression and the new expression. Cover each outage with several healthy minutes on both sides.
3. Run it again over a window containing only full-outage minutes. The success metrics are then entirely empty, and the new rate must still be 100. This is the main syntax and empty-series check.
4. Record the first pair of consecutive minutes above 5% under each formula. Also record the highest rate under each. The old one should reproduce the reported 9300%.

## Risks and edge cases

- **Empty series.** A long outage has no target responses at all. `SUM` over an array is meant to tolerate this, and step 3 proves it. If CloudWatch rejects the expression or returns no points, change the expression and repeat the replay.
- **AWS access.** The export needs credentials in the implementing thread. If they are missing or the data is gone, report it as blocked so it goes back to the owner. Do not invent values or run a drill.
- **Production does not update on merge.** The deploy workflow applies only the ECS service and task definitions. An administrator must apply the alarm and dashboard afterwards, for example with `-target=aws_cloudwatch_metric_alarm.errors -target=aws_cloudwatch_dashboard.prod`. Targeting the dashboard also pulls in its dependencies, so inspect the plan for probe changes from #353. The PR should list this as a follow-up.
- **Parallel work.** #353 may edit the same Terraform file. Keep edits to the locals, the `errors` alarm and the 5xx widget, and rebase before merge.
- **Partial outages.** The percentage is now lower than before when some requests never reached a target, because successful requests are weighed correctly. This is intended.
- **Other hosts.** Load-balancer 5xx for the landing site are included, as the owner accepted.

## Verification by criterion

`test_error_rate.py` reads the expression from `observability.tf` and evaluates it for one minute at a time, implementing only `FILL`, `SUM`, `IF` and arithmetic. It also reads the replay CSV.

| Criterion | How it is verified |
| --- | --- |
| 1 | Several input combinations, including load-balancer-only errors, all stay within 0 to 100. |
| 2 | No data and all zeros both give 0. |
| 3 | `e5 = 93` with no target responses gives 100. |
| 4 | The CSV has two consecutive full-outage minutes above 5% in `new_rate_pct`. |
| 5 | The alarm description and the runbook both state "app responses plus load-balancer 5xx". |
| 6 | `t2 = 100, e5 = 100` gives 50. |
| 7 | No target responses with `e5 = N` gives 100. `RequestCount` is not an input of the expression. |
| 8 | Only `t2` gives 0. |
| 9 | The alarm and the widget both reference `local.error_rate_expression` and `local.error_rate_inputs`, and no other rate formula remains. |
| 10 | Every recorded `new_rate_pct` is at most 100 and matches the offline evaluation of that row within 0.01. |

Also run `terraform fmt -check -recursive`, `terraform init -backend=false`, `terraform validate` and `terraform test` in `infra/pilot`, plus the existing `infra/chaos/test_fast_probe_tf.py`, which reads the same Terraform file.

No ADR needed: this corrects the calculation of an existing alarm within the current monitoring design, and the definition is recorded in the specification, the runbook and a Terraform comment.
