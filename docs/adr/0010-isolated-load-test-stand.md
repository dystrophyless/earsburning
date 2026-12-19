# ADR 0010. Run cloud load tests on an isolated, no-egress stand with derived production images and an enforced budget

Status: Proposed. Issue #287.

## Context

#198 needs cloud numbers for seven tiers up to 100K users. The owner requires:
- production images of one commit on PostgreSQL through PgBouncer, with ECS Fargate autoscaling and ADOT;
- a k6 generator in the same VPC;
- no third-party calls;
- a hard $60 cap and one-command teardown;
- one Before/After tuning cycle on the nginx limits, PgBouncer pool and indexes.

Several facts shape the design:
- Those settings are baked into the production images in `infra/app`, which this work must not change.
- nginx trusts `X-Forwarded-For` only from `172.16.0.0/12`.
- The app sets Secure cookies.
- PgBouncer uses SCRAM, and every database client gets the password as an ECS secret.
- AWS Budgets lags by 8–24 hours.
- AWS restarts a stopped RDS instance after seven days.
- Autoscaling gives no guaranteed time to scale back in.
- ECR repositories must exist before images are pushed.
- An ECS exec-form command does not expand environment variables.

## Decision

**Isolated stand**
- A separate Terraform root, `infra/loadtest`, with its own state, a VPC in `172.16.0.0/12`, no internet gateway or NAT, AWS endpoints only, and a DNS Firewall that blocks every other name.
- Three phases: foundation, image and tuning publication, then a digest-pinned compute apply.

**Production fidelity**
- Production task topology and authentication. The password reaches every database client only as an ECS secret, and the generator has none.
- Thin derived proxy and PgBouncer images change only rate, connection and pool settings. The nginx configuration is checked inside the built image and recorded against its digest.
- One tuning file per configuration drives the proxy build and the Terraform pool variables.
- Before every tier, the runner waits for the deployment to settle and checks every serving task's digest, pool settings and PgBouncer startup log. It also records the actual index inventory.
- An internal HTTPS ALB with a self-signed certificate. Certificate verification is skipped only for `*.elb.amazonaws.com`.

**Generator**
- Sharded k6 runs on Fargate Spot with role-specific entry options, a common start time, early abort disabled and a hard timeout.
- Breaches are judged from aggregate hold-window data.

**Budget**
- A ledger reserves the stand's worst-case fixed cost, including maximum app capacity for the whole lifetime, through final cleanup.
- Every task launch is first reserved at its ceiling within $60. One-off timeouts are passed as numeric command arguments.
- A reaper Lambda stops hourly charges at expiry or on a budget alert. Two scheduled final cleanups, run well before day 7, delete the database and every remaining billable resource, including every S3 object version.

## Alternatives

- **Reuse the pilot VPC or images**: breaks isolation.
- **NAT with egress filtering**: more cost and risk of leaks.
- **Make the production limits read environment variables**: outside this track.
- **A standalone PgBouncer service**: changes pool semantics.
- **Remove database credentials from the clients**: breaks SCRAM authentication.
- **Drop Secure cookies**: changes app behavior.
- **Rely on the runner or Budgets alone**: a crash or the reporting lag could overspend.
- **Only stop RDS**: it restarts on day 7.
- **Reserve app capacity only around tiers**: no scale-in guarantee.
- **Expand the timeout from the environment in exec form**: does not work.
- **Verify only the desired task definition**: misses mixed deployments.
- **A single apply with `-target`**: fragile.

## Consequences

- Results reflect production code, authentication and limits, without third-party latency. Tuned values apply to the stand only, and production adoption needs a separate Issue that changes `infra/app`.
- The worst-case reservation may force a smaller `app_max_tasks` or a shorter lifetime.
- The operator must verify prices, activate the cost allocation tag, request quotas, follow the phase order and finish within the stand's lifetime.
