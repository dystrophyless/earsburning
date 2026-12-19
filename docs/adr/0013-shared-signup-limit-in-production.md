# ADR 0013. Count signups per client in the shared database and enable the limit in production

Status: Proposed. Issue #302. Supersedes ADR 0007.

## Context

ADR 0007 added a per-client signup limit (5 per rolling hour) for red-team finding RT-2. It is keyed on `X-Real-IP` from a trusted proxy, enabled only with `--trust-proxy-client-ip`, and kept in each process's memory. It was enabled on DEV only. Production autoscales from one to six app tasks behind the load balancer (#215). In-memory counters there would allow up to 5 signups per task, so up to 30 per client per hour. Requests spread over the tasks would also make the limit unpredictable. Production's proxy already resolves the real client address from the load balancer's range, but it doesn't pass it to the backend. The owner chose to fix the limit for any number of tasks, rather than accept a per-task limit or pin the service to one task.

## Decision

- Signup reservations are rows in `signup_slots(id, client, at)` in the application database: migration 0006 on PostgreSQL, created by the store on SQLite. One row is written per signup attempt that passes the check. It is deleted if account creation fails and pruned once older than the window.
- The check and the insert run in one transaction under the existing database write lock: `BEGIN IMMEDIATE` on SQLite, a transaction-scoped advisory lock on PostgreSQL. Every task and thread sees one consistent count.
- The database-backed limiter is the default. The in-memory limiter remains only as an explicitly injected test double. No runtime path falls back to per-process counting.
- Production enables the limit. Its proxy takes the last `X-Forwarded-For` entry only from `172.16.0.0/12` with recursion off and overwrites `X-Real-IP`. The load balancer is pinned to the `append` mode. The task definition passes `--trust-proxy-client-ip` when the Terraform variable `trust_proxy_client_ip` is `true`, which is the default.
- Rollback is to set the variable to `false` and redeploy. The table stays, and an image rollback needs no schema change.
- The client key, the fail-closed shared key for a missing or invalid header, and the limit of 5 per hour stay as in ADR 0007.

## Alternatives

- Keep in-memory counters and accept 5 per task: rejected by the owner, because the limit would scale with autoscaling.
- Pin the production service to one task: rejected, because it undoes #215's availability and capacity.
- An atomic upsert counter per client and fixed window: rejected. A fixed window allows up to 10 signups across a window boundary. It also makes releasing one failed attempt ambiguous.
- A per-client advisory lock instead of the global write lock: deferred. Signups are rare, and reusing RT-1's lock keeps one locking pattern. Revisit if write contention appears.
- An external store such as Redis: rejected. It's a new service for a single low-volume counter.
- Making the limit configurable: out of scope by the owner's decision.

## Consequences

- RT-2 is closed in production for any number of tasks, and forged headers can't get around it.
- Each signup adds one short write-locked transaction, plus one more when it fails. Login-failure writes share the same lock.
- The database briefly stores client addresses or IPv6 `/64` prefixes, at most one hour plus pruning. They are never exposed in responses, logs or analytics.
- People behind one shared address share 5 signups per hour.
- Any change to the load balancer's header mode, the trusted range or the proxy header setup must keep this chain intact. The Terraform and proxy tests enforce it.
- ADR 0007 is marked `Superseded by 0013`.
