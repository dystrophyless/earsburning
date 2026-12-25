# ADR 0025. Run production on one Lightsail server with Docker Compose

Status: Proposed. Issue #377. Supersedes ADR 0005, 0010 and 0019. Narrows ADR 0018 and 0023.

## Context

The previous AWS account is lost, with its data. The owner wants the lowest practical cost. The course part that required managed infrastructure is already graded. The new account allows only `ap-south-1` and is on the Free plan (#379).

## Decision

- One 2 GB Lightsail instance (`small_3_1`) in Mumbai (`ap-south-1`) runs nginx, the app with in-process collection, PostgreSQL and certbot under Docker Compose.
- Let's Encrypt provides certificates and Name.com hosts DNS.
- A daily dump goes to a private, encrypted S3 bucket with a 14-day Object Lock. The server's key can only add objects.
- nginx is the only trusted proxy. It overwrites both forwarded-address headers with the connecting address. The shared signup limit of ADR 0018 is unchanged.
- The privacy mail records of ADR 0023 move to Name.com unchanged.
- The old infrastructure code, the cloud DEV and the load-test stand are removed.

## Alternatives

- Keeping ECS, the load balancer and RDS: several times the cost.
- Serverless: offered and declined by the owner.
- SQLite on the server: less to run, but production behaviour and migrations are built and tested on PostgreSQL.

## Consequences

- About $12 a month.
- Releases cause short downtime, and losing the server can lose data written since the last backup.
- No autoscaling, firewall service, traces or dashboards.
- The Free plan closes the account when its credits or term end, unless upgraded first.
