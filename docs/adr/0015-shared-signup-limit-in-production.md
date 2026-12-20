# ADR 0015. Count signups per client in the shared database and enable the limit in production

Status: Proposed. Issue #302. Supersedes ADR 0007.

## Context

ADR 0007 added a per-client signup limit (5 per rolling hour) for red-team finding RT-2. It is keyed on `X-Real-IP` from a trusted proxy, enabled with `--trust-proxy-client-ip`, kept in each process's memory, and turned on for DEV only.

Production autoscales from one to six app tasks (#215). ADR 0007 reserved a slot and created the account in separate commits, which leaks quota on crashes. Production's deploy workflow rolls back by re-applying older images with current Terraform inputs. The existing Terraform tests pin the app container's exact command and environment.

An older proxy forwards a client's own `X-Real-IP`. Counting mismatched values under one shared key would give such a client 5 extra signups next to its 5 matched ones.

Verifying the limit in production creates test accounts that must be removed safely. Account data has no foreign keys. Product writes don't take the database write lock, and profile facts can exist without a profile row.

## Decision

- **Shared storage, atomic admission.** Slots are rows in `signup_slots(id, client, at)`: migration 0006 on PostgreSQL, created by the store on SQLite. For a signup with client keys, one write-locked transaction prunes expired slots, refuses if any key is at the limit, and inserts the user, attribution, one slot per key and the session. All of it commits or none of it does. The password is hashed first.
- **In-memory limiter.** The database admission is the default. The in-memory limiter stays only as an injected test double. No runtime path falls back to per-process counting.
- **The mode travels with the image.** The production entrypoint carries `--trust-proxy-client-ip`. The same release's proxy overwrites `X-Real-IP` with the last `X-Forwarded-For` entry, taken only from `172.16.0.0/12` with recursion off. The load balancer is pinned to `append`.
- **Off switch only.** `trust_proxy_client_ip` (default `true`) adds nothing when `true`, and `EB_TRUST_PROXY_CLIENT_IP=0` when `false`. Terraform can't enable the mode. Any other value stops startup.
- **Combined keys.** In trusted mode, a request counts under the `X-Real-IP` key. If `X-Forwarded-For` is present and its last entry maps to a different key, or is invalid, the request also counts under that key (or the shared key). A request is admitted only if every key is below the limit.
- **Account-write coordination.** Every transaction that creates rows for a user account first holds the user row: `FOR KEY SHARE` on PostgreSQL, `BEGIN IMMEDIATE` on SQLite. It fails with `AccountGone` if the row is missing. Requests map that to `401`, and background jobs skip the account.
- **Cleanup.** The live-check cleanup tool locks the listed user rows (`FOR UPDATE`), checks eligibility, and deletes in the same transaction. Eligibility means a run-identified email, created after the run started, and no rows in any classified account-owned table, including profile facts by key prefix. It refuses if the schema has an unclassified account or email table.
- **Unchanged from ADR 0007.** The client key format, the shared key for missing or invalid values, and the limit of 5 per hour.

## Alternatives

- In-memory counters accepting 5 per task, or pinning one task: rejected (owner, #215).
- Setting the flag in the task definition command or as an enabling environment variable: rejected. It breaks pinned Terraform tests and makes rollback unsafe.
- Changing the deploy rollback, or a shared secret header between proxy and backend: rejected. More moving parts than tying the mode to the image pair.
- Counting mismatched requests only under the load balancer's address: rejected. Without a proxy in front, the client controls that entry. The combined rule keeps both bounds.
- Counting mismatched requests only under the shared key: rejected, because it adds a second quota.
- Foreign keys from account tables to `users`: rejected. That is a broad schema change on existing data, and SQLite can't add them in place. Profile facts have no account column.
- Table locks during cleanup: rejected. They block all product writes and still miss writers that authenticated earlier.
- A drain delay before deletion: rejected. Background work and long requests have no hard upper bound.
- A fixed-window upsert counter, or an external store such as Redis: rejected (boundary doubling; a new service).

## Consequences

- RT-2 is closed in production for any number of tasks, including behind a proxy without the override.
- A rollback to a release before this change reopens RT-2 but never trusts client headers. Switching off is one variable and a redeploy.
- Limited signups take the global write lock briefly. Account-row writes take a light row lock on PostgreSQL, and on SQLite they take the write lock at the start of their transaction.
- A write for a deleted account is refused. Accounts are deleted only by the cleanup tool, so nothing else changes.
- A new account-owned table must be classified in `discover/account_guard.py`, and its row-creating writes must hold the account. Cleanup refuses until the table is classified.
- The database briefly holds client addresses or IPv6 `/64` prefixes, at most one hour plus pruning.
- People behind one shared address share 5 signups per hour.
- Changes to the load balancer's header mode, the trusted range or the proxy's header setup must keep this chain intact. Tests enforce it.
- ADR 0007 is marked `Superseded by 0015`.
