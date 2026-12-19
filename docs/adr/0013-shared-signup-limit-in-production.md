# ADR 0013. Count signups per client in the shared database and enable the limit in production

Status: Proposed. Issue #302. Supersedes ADR 0007.

## Context

ADR 0007 added a per-client signup limit (5 per rolling hour) for red-team finding RT-2. It is keyed on `X-Real-IP` from a trusted proxy, enabled with `--trust-proxy-client-ip`, kept in each process's memory, and turned on for DEV only.

Production autoscales from one to six app tasks (#215). In-memory counters there would allow 5 signups per task. ADR 0007 also reserved a slot and created the account in separate commits, so a crash or a failed cleanup could use up quota without creating an account.

Production's deploy workflow rolls back by re-applying the previous release's images with the current Terraform inputs. So a setting held in Terraform could pair "trust the header" with an older proxy that forwards a client's own `X-Real-IP`.

The existing Terraform tests pin the app container's exact command and environment.

## Decision

- **Shared storage, atomic admission.** Signup slots are rows in `signup_slots(id, client, at)`: migration 0006 on PostgreSQL, created by the store on SQLite. For a signup with a client key, one write-locked transaction (`BEGIN IMMEDIATE` on SQLite, a transaction-scoped advisory lock on PostgreSQL) prunes expired slots, counts the client's slots, refuses at the limit, and inserts the user, attribution, slot and session. All of it commits or none of it does. The password is hashed before the transaction.
- **In-memory limiter.** The database admission is the default. The in-memory limiter stays only as an explicitly injected test double. No runtime path falls back to per-process counting.
- **The mode travels with the image.** The production app image's entrypoint carries `--trust-proxy-client-ip`. The proxy image of the same release overwrites `X-Real-IP` with the last `X-Forwarded-For` entry, taken only from `172.16.0.0/12` with recursion off. The load balancer is pinned to the `append` mode.
- **Off switch only.** The Terraform variable `trust_proxy_client_ip` (default `true`) adds nothing when `true`. When `false` it adds `EB_TRUST_PROXY_CLIENT_IP=0`, which turns the mode off. Terraform can't turn the mode on. Any other value of the setting stops the server at startup.
- **Proxy-consistency check.** In trusted mode, when `X-Forwarded-For` is present, the backend accepts `X-Real-IP` only if it maps to the same key as the last `X-Forwarded-For` entry. Otherwise it uses the shared fail-closed key. Without `X-Forwarded-For`, ADR 0007's behaviour applies.
- **Unchanged from ADR 0007.** The client key (IPv4 as is, IPv6 by its `/64`), the shared key for missing or invalid values, and the limit of 5 per hour.

## Alternatives

- In-memory counters, accepting 5 per task: rejected by the owner, because the limit would scale with autoscaling.
- Pinning production to one task: rejected, because it undoes #215.
- Setting the flag in the task definition command or as an enabling environment variable from Terraform: rejected. It changes the pinned command or environment that existing tests assert. It also lets a rollback with current inputs enable trust behind an older proxy.
- Changing the deploy workflow's rollback to reset the setting: rejected. It's more moving parts than tying the mode to the image pair.
- A shared secret header between proxy and backend: rejected. It needs secret distribution into the nginx image. The consistency check gives fail-closed behaviour without a secret.
- Reserve and release in separate commits (ADR 0007): rejected, because it leaks quota on crashes.
- A fixed-window upsert counter: rejected, because it allows up to 10 signups across a window boundary.
- An external store such as Redis: rejected. It's a new service for one low-volume counter.

## Consequences

- RT-2 is closed in production for any number of tasks. Forged `X-Forwarded-For` or `X-Real-IP` can't get around it, even behind a proxy that lacks the override.
- A rollback to a release before this change reopens RT-2 but never trusts client headers. Switching off is one variable and a redeploy, with no schema rollback.
- Limited signups take the global write lock for a few single-row writes. Login-failure writes share it.
- Any stand that runs the production image behind a proxy without the override counts its HTTP signups under one shared key. It can use the off switch. The load-test stand seeds users without a client key, so it is unaffected.
- The database briefly holds client addresses or IPv6 `/64` prefixes, at most one hour plus pruning. They are never exposed.
- People behind one shared address share 5 signups per hour.
- Changes to the load balancer's header mode, the trusted range or the proxy's header setup must keep this chain intact. The Terraform, proxy and image tests enforce it.
- ADR 0007 is marked `Superseded by 0013`.
