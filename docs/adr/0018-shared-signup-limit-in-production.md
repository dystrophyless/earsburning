# ADR 0018. Count signups per client in the shared database and enable the limit in production

Status: Proposed. Issue #302. Supersedes ADR 0007.

Note (#340): [ADR 0022](0022-email-first-signup.md) adds email-first enrollment. The account is created at password completion, which keeps the completed-signup admission below; signup starts and email sends have their own limits.

## Context

ADR 0007 added a per-client signup limit (5 per rolling hour) for red-team finding RT-2. It is keyed on `X-Real-IP` from a trusted proxy, enabled with `--trust-proxy-client-ip`, kept in each process's memory, and turned on for DEV only.

Production autoscales from one to six app tasks (#215). ADR 0007 reserved a slot and created the account in separate commits, which leaks quota on crashes. The deploy workflow rolls back by re-applying older images with current Terraform inputs. The Terraform tests pin the app container's exact command and environment. An older proxy forwards a client's own `X-Real-IP`.

Verifying the limit in production creates test accounts that must be removed safely. Account data has no foreign keys. Many modules write account rows, including sessions, verification and referral codes, billing, free-check and reminder rows, and product data. Some take the database write lock, most don't. Login checks the password before its write transaction. Profile facts can exist without a profile row.

The server opens every store on one database. Some tests open stores on separate SQLite files, without a `users` table next to the data.

## Decision

- **Shared storage, atomic admission.** Slots are rows in `signup_slots(id, client, at)`: migration 0008 on PostgreSQL, created by the store on SQLite. For a signup with client keys, one write-locked transaction prunes expired slots, refuses if any key is at the limit, and inserts the user, attribution, one slot per key and the session. The password is hashed first.
- **In-memory limiter.** The database admission is the default. The in-memory limiter stays only as an injected test double.
- **The mode travels with the image.** The production entrypoint carries `--trust-proxy-client-ip`. The same release's proxy overwrites `X-Real-IP` with the last `X-Forwarded-For` entry, taken only from `172.16.0.0/12` with recursion off. The load balancer is pinned to `append`.
- **Off switch only.** `trust_proxy_client_ip` (default `true`) adds nothing when `true`, and `EB_TRUST_PROXY_CLIENT_IP=0` when `false`. Terraform can't enable the mode. Any other value stops startup.
- **Combined keys.** A request counts under its `X-Real-IP` key and, when `X-Forwarded-For`'s last entry maps to a different or invalid key, also under that key (or the shared key). Every key must be below the limit.
- **Account-write coordination.**
  - Every transaction that creates rows owned by a user account holds the account before writing. The hold comes right after the transaction's database write lock, if it takes one.
  - Where the database has a `users` table, the hold selects the user row (`FOR KEY SHARE` on PostgreSQL, under the SQLite write lock) and fails with `AccountGone` if the row is missing. Bulk writers lock their accounts in `account` order.
  - Where the database has no `users` table, no account in it can be deleted, so the hold only takes the SQLite write lock.
  - Requests map `AccountGone` to `401`. Sign-in and verification fail as if the credentials or address were unknown. Background jobs skip the account. Login-throttling rows are exempt.
- **Session ownership.** Login reads the account id together with the password hash and issues the session only if the held account for that email is the same id.
- **Cleanup.** The live-check cleanup tool works on one database that holds `users` and every classified table. It takes the database lock, locks the listed users with `FOR UPDATE` in `account` order, checks eligibility and deletes in the same transaction. Eligibility means a run-identified email, created after the run started, and no rows in any classified account-owned table, including profile facts by key prefix. Each listed account also needs a proof derived from its live signup session, recorded in `signup_sessions` apart from `sessions` so the previous release's session insert still works after a rollback; login sessions and replaced accounts have no such record. It refuses unclassified tables, missing classified tables and databases without `users`.
- **Unchanged from ADR 0007.** The client key format, the shared key for missing or invalid values, and the limit of 5 per hour.

## Alternatives

- In-memory counters accepting 5 per task, or pinning one task: rejected (owner, #215).
- The flag in the task definition command or an enabling environment variable: rejected. It breaks pinned Terraform tests and makes rollback unsafe.
- Changing the deploy rollback, or a shared secret between proxy and backend: rejected. More moving parts than the image pair.
- Counting mismatched requests under only one key: rejected. One key either loses the bound without a proxy or adds a second quota.
- Foreign keys from account tables to `users`: rejected. That is a broad schema change on existing data, SQLite can't add them in place, profile facts have no account column, and split files can't reference across databases.
- Checking users in a separately configured auth database from every store: rejected. The server uses one database, and cross-database checks can't be made atomic.
- Table locks or a drain delay during cleanup: rejected. Both block too much, and neither bounds writers that authenticated earlier.
- Re-checking only the email at session time: rejected, because a replacement account can reuse the email.
- A fixed-window upsert counter, or an external store such as Redis: rejected.

## Consequences

- RT-2 is closed in production for any number of tasks, including behind a proxy without the override.
- A rollback to a release before this change reopens RT-2 but never trusts client headers. Switching off is one variable and a redeploy.
- Limited signups take the database write lock briefly. Account-row writes take a light row lock and a catalogue lookup on PostgreSQL, and on SQLite they take the write lock at the start of their transaction.
- A write for a deleted account is refused in the database that holds users. Accounts are deleted only by the cleanup tool, so nothing else changes.
- Stores opened on a database without `users` stay unguarded. That is safe because no account there can be deleted. Every deployment that serves users must keep users and data in one database, which is how the server runs.
- Every new account-owned table must be classified in `discover/account_guard.py`, and its row-creating writes must hold the account. Cleanup and CI refuse until the table is classified.
- The database briefly holds client addresses or IPv6 `/64` prefixes, at most one hour plus pruning.
- People behind one shared address share 5 signups per hour.
- Changes to the load balancer's header mode, the trusted range or the proxy's header setup must keep this chain intact. Tests enforce it.
- ADR 0007 is marked `Superseded by 0018`.
