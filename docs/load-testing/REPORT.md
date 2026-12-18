# Progressive load test report

Issue [#198](https://github.com/dystrophyless/earsburning/issues/198), requirements §2.6. The values in the target columns are modeled. Measured cells are pending operator runs against an isolated, production-like fixture deployment under the shared $30 budget.

| Target users | Concurrent sessions | Browser + protocol VUs (allocated) | Target protocol RPS | Achieved RPS | API p50 / p95 / p99 (ms) | LCP / FCP / INP p95 (ms) | API errors % | DB CPU % / connections | ECS running task count | Measured cost |
| ---: | ---: | ---: | ---: | --- | --- | --- | --- | --- | --- | --- |
| 1,000 | 100 | 1 + 125 | 12.25 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |
| 5,000 | 500 | 1 + 625 | 61.25 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |
| 10,000 | 1,000 | 2 + 1,250 | 122.50 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |
| 25,000 | 2,500 | 2 + 3,125 | 306.25 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |
| 50,000 | 5,000 | 3 + 6,250 | 612.50 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |
| 75,000 | 7,500 | 3 + 9,375 | 918.75 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |
| 100,000 | 10,000 | 4 + 12,500 | 1,225.00 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |

## Model and methodology

- Assume 10% of target active users are in session at peak. One protocol iteration models one session, with about 60 seconds of think time between requests plus application latency. By Little’s Law, concurrent sessions `L = users × 0.10` and peak session arrivals `λ = L / 60 seconds`. The executor schedules `L` starts per minute to preserve fractional starts per second. Allocate `ceil(λ × 60 × 1.25)` protocol VUs to absorb latency and think-time variation. Browser VUs are independent probes.
- Protocol sessions have 7 requests for readers, 7 for creators, 9 for search/filter users and 10 for async-heavy users. The default weights give `0.60×7 + 0.25×7 + 0.10×9 + 0.05×10 = 7.35` requests per session. Multiply `λ` by 7.35 for the target protocol RPS. Browser requests and the preflight hit are outside that target. For 25K, `L = 2,500`, `λ = 41.67/s` and target RPS is 306.25.
- Use the [operator runbook](../../loadtest/README.md). Rehearse with a small arrival override, then progress from the 1K default through each tier as the measured results and cumulative budget allow. The first three tiers use a 2-minute ramp, 5-minute hold and 30-second down ramp. Starting at 25K the ramp is capped at 1 minute and the hold at 2 minutes, with the same 30-second down ramp. Record the actual arrival rate and duration if changed. Allow up to 100 seconds for in-flight protocol sessions to drain.
- Record UTC stage boundaries and the exact revision, host shape, replicas, database SKU and pool settings, data volume, generator configuration, environment overrides and budget assumptions. Capture k6 actual request count per second, HTTP duration percentiles and HTTP errors from `scenario=protocol` samples in the steady hold window. Record dropped iterations, session errors, achieved arrival rate and generator CPU, memory and network alongside the table. If the generator saturates or drops starts, report the observed coverage before drawing capacity conclusions.
- Chromium clicks from the landing page to sign-in, types credentials and submits them, reloads the feed after the client-side transition and applies a date filter. Use k6’s browser vitals filtered to the feed document and report the p95 and sample count for each. Also capture whole-journey failures and distinguish initial render from the explicit feed reload. If a vital has no samples, keep it pending. [k6 browser metrics](https://grafana.com/docs/k6/latest/using-k6-browser/metrics/)
- Align the hold window with OpenTelemetry and infrastructure dashboards. Export RDS CPU and connection counts, app task count, CPU and memory, request/DB traces, and errors by route. Record the sampling interval and report peaks for DB CPU, DB connections and running ECS task count. Use the shortest available interval and retain the UTC charts if the burst spans only a few measurement periods. Estimate the run cost before starting and reconcile the measured cost using attributable usage for compute, DB, networking, load generation and logs.
- Stop increasing tiers after failed error/latency thresholds, dropped arrivals or evidence of saturation. Rerun the same workload after each tuning change and record the before/after metrics. Record the results for each distinct configuration.

## Local verification

Docker k6 1.4.0 with Chromium passed inspection for all three entry points. An isolated SQLite fixture smoke at a 0.067 sessions/s override completed two sign-in and feed-filter journeys alongside one creator session. It recorded two feed samples each for LCP, FCP and INP, with zero journey errors, protocol errors or dropped iterations. A separate single-session async smoke passed all ten API checks, including profile and product writes and confirmation that collection reached the ready state. These runs used only the local fixture network.

## Local limit and tuning, 18 December 2026

These runs use the production app image tagged 60abf2c177b7 with the Discover and fixture sources from 0f4d4db mounted read-only, one disposable SQLite database per tier, and k6 1.4.0 with Chromium on a Docker internal network. Docker reported 8 CPUs and 3.74 GiB of memory. The generator had a 2100 MiB limit. Each run used default rates and persona weights, 30 s ramp, 90 s hold and 30 s down. The cloud table remains separate because there was no RDS, ECS or ADOT in this network.

| Tier / journal | Preflight UTC | Protocol samples in hold | RPS | p50 / p95 / p99 ms | Failed in hold | Feed LCP / FCP / INP p95 ms (samples each) |
| --- | --- | ---: | ---: | --- | --- | --- |
| 1K DELETE | 17:49:57 | 911 | 10.12 | 20.85 / 255.43 / 1282.64 | 0 | 1578 / 510 / 142 (9) |
| 1K WAL | 17:55:05 | 870 | 9.67 | 26.20 / 201.33 / 747.61 | 0 | 767 / 312 / 118 (9) |
| 5K DELETE | 18:00:08 | 890 partial | aborted | 249.57 / 5478.76 / 6572.13 | 68 | 2600 / 1107 / 165 (2) |
| 5K WAL | 18:03:33 | 1460 partial | aborted | 51.69 / 5140.75 / 5273.24 | 85 | 824 / 441 / 161 (3) |

Counts and inclusive percentiles use k6 JSON protocol completions from 30 to 120 seconds after preflight, truncated on abort. Vitals cover all feed reloads. Both 1K runs finished 199 protocol sessions with zero failed checks and nine successful browser journeys. Each recorded nine failed browser requests out of 198. All four runs reported zero dropped iterations.

At 5K the fixture repeatedly logged `sqlite3.OperationalError: database is locked`. On the same database between runs, execute `PRAGMA journal_mode=WAL;` through SQLite and verify the returned mode before repeating. This lets readers proceed during writes. Overall HTTP errors including preflight fell from 68/1083 (6.28% rounded) to 85/1662 (5.11%). Overall throughput rose from 16.28 to 22.33 requests/s. The second run still logged 86 lock-error lines. Both runs crossed the 5% abort threshold and exited 99, so the durations and request mixes differ. WAL only partially mitigated contention. Stop here and use a private PostgreSQL fixture before raising the load. This limit does not measure production capacity. The [CloudWatch export](../infra/healthy-targets.csv) belongs to the separate task-kill drill.
