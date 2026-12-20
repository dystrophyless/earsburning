# ADR 0015. Count signups per client in the shared database and enable the limit in production

Status: Proposed. Issue #302. Supersedes ADR 0007.

## Context

ADR 0007 added a per-client signup limit (5 per rolling hour) for red-team finding RT-2. It is keyed on `X-Real-IP` from a trusted proxy, enabled with `--trust-proxy-client-ip`, kept in each process's memory, and turned on for DEV only.

Production autoscales from one to six app tasks (#215). ADR 0007 reserved a slot and created the account in separate commits, which leaks quota on crashes. The deploy workflow rolls back by re-applying older images with current Terraform inputs. The Terraform tests pin the app container's exact command and environment. An older proxy forwards a client's own `X-Real-IP`.

Verifying the limit in production creates test accounts that must be removed safely. Account data has no foreign keys, and many modules write account rows, including sessions, verification and referral codes, billing and free-check rows, and product data. Some of them take the database write lock and most don't. Profile facts can exist without a profile row.

## Decision

- **Shared storage, atomic admission.** Slots are rows in `signup_slots(id, client, at)`: migration 0007 on PostgreSQL, created by the store on SQLite. For a signup with client keys, one write-locked transaction prunes expired slots, refuses if any key is at the limit, and inserts the user, attribution, one slot per key and the session. All of it commits or none of it does. The password is hashed first.
- **In-memory limiter.** The database admission is the default. The in-memory limiter stays only as an injected test double.
- **The mode travels with the image.** The production entrypoint carries `--trust-proxy-client-ip`. The same release's proxy overwrites `X-Real-IP` with the last `X-Forwarded-For` entry, taken only from `172.16.0.0/12` with recursion off. The load balancer is pinned to `append`.
- **Off switch only.** `trust_proxy_client_ip` (default `true`) adds nothing when `true`, and `EB_TRUST_PROXY_CLIENT_IP=0` when `false`. Terraform can't enable the mode. Any other value stops startup.
- **Combined keys.** A request counts under its `X-Real-IP` key. When `X-Forwarded-For` is present and its last entry maps to a different or invalid key, the request also counts under that key (or the shared key). Every key must be below the limit.
- **Account-write coordination.** Every transaction that creates rows owned by a user account holds the user row before writing: `FOR KEY SHARE` on PostgreSQL, the `BEGIN IMMEDIATE` write lock on SQLite. A missing row raises `AccountGone`. When the transaction takes the database write lock, the hold comes right after it, so the lock order is always database lock, then user row. Requests map `AccountGone` to `401`, sign-in and verification fail as if the credentials were wrong, and background jobs skip the account. Login-throttling rows, written for any address, are exempt.
- **Cleanup.** The live-check cleanup tool takes the database lock, locks the listed users with `FOR UPDATE`, checks eligibility and deletes in the same transaction. Eligibility means a run-identified email, created after the run started, and no rows in any classified account-owned table, including profile facts by key prefix. One module holds the classification, and cleanup refuses when the schema has an unclassified account or email table.
- **Unchanged from ADR 0007.** The client key format, the shared key for missing or invalid values, and the limit of 5 per hour.

## Alternatives

- In-memory counters accepting 5 per task, or pinning one task: rejected (owner, #215).
- The flag in the task definition command or an enabling environment variable: rejected. It breaks pinned Terraform tests and makes rollback unsafe.
- Changing the deploy rollback, or a shared secret between proxy and backend: rejected. More moving parts than the image pair.
- Counting mismatched requests only under the load balancer's address or only under the shared key: rejected. The first loses the bound without a proxy, the second adds a second quota.
- Foreign keys from account tables to `users`: rejected. That is a broad schema change on existing data, SQLite can't add them in place, and profile facts have no account column.
- Table locks or a drain delay during cleanup: rejected. Both block too much, and neither bounds writers that authenticated earlier.
- A fixed-window upsert counter, or an external store such as Redis: rejected.

## Consequences

- RT-2 is closed in production for any number of tasks, including behind a proxy without the override.
- A rollback to a release before this change reopens RT-2 but never trusts client headers. Switching off is one variable and a redeploy.
- Limited signups take the database write lock briefly. Account-row writes take a light row lock on PostgreSQL, and on SQLite they take the write lock at the start of their transaction.
- A write for a deleted account is refused. Accounts are deleted only by the cleanup tool, so nothing else changes.
- Every new account-owned table must be classified in `discover/account_guard.py`, and its row-creating writes must hold the account. Cleanup and CI refuse until the table is classified.
- The database briefly holds client addresses or IPv6 `/64` prefixes, at most one hour plus pruning.
- People behind one shared address share 5 signups per hour.
- Changes to the load balancer's header mode, the trusted range or the proxy's header setup must keep this chain intact. Tests enforce it.
- ADR 0007 is marked `Superseded by 0015`.
