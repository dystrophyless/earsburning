## Goal

Anyone on the internet can open earsburning in production and sign up. Red-team finding RT-2 showed that one client can create any number of accounts. That multiplies every quota counted per account, such as reply and draft limits. #284 closed RT-2 on DEV only. Production still runs the backend without the per-client signup limit. Production also runs up to six app instances behind a load balancer, so a limit kept in each instance's memory would let one client sign up five times per instance.

After this change, production counts signups by the real client address. Its proxy takes that address from the load balancer, and the client can't forge it, even behind an older proxy. The counters live in the shared database, so one client gets at most 5 successful signups per rolling hour, however many app instances run. Operators can switch the limit off with one configuration value and a redeploy. Rolling back to an older release is always safe. The live check's test accounts can be removed without ever deleting a real account, leaving orphaned data or handing a session to the wrong account. Nothing else about production behaviour changes.

## Acceptance criteria

- [ ] The production proxy sets `X-Real-IP $remote_addr` after resolving the real client address only from the load balancer's private range, with recursion off, like DEV.
- [ ] The production backend starts with `--trust-proxy-client-ip`; a Terraform or image test fails if either part is missing.
- [ ] A forged `X-Forwarded-For` header from the client cannot change the counted client.
- [ ] After release, six signups from one client with rotating `X-Forwarded-For` return five `201` and then `429`; the output is attached here.
- [ ] Existing tests pass and no production behavior other than the signup limit changes.
- [ ] Signup limit counters are stored in the application database. They work on PostgreSQL in production and on SQLite for local runs and tests. A schema migration with the next free number creates the storage, and both databases pass the migration checks.
- [ ] Two app instances that share one database together allow exactly 5 successful signups per client per rolling hour. The sixth returns `429` from whichever instance serves it. An automated test proves this on SQLite and on PostgreSQL.
- [ ] Concurrent signups from one client across instances can't exceed 5 successes per hour. A test fires at least 10 simultaneous signups for one client against a shared database and gets exactly 5 successes.
- [ ] A signup that fails at any point after the limit check (an already taken email, a database error, or a crash before commit) doesn't use up the client's quota. The quota check, the account, its attribution and its session commit together or not at all. A test injects a failure after the account insert and shows that neither the account nor the quota use remains, on SQLite and on PostgreSQL. Invalid input is rejected before the limit is checked and isn't counted.
- [ ] Different clients have independent quotas. A sixth signup from a second client right after the first client is limited returns `201`.
- [ ] After the rolling hour passes, the client can sign up again, and expired counter rows are removed. A test with a controlled clock proves both.
- [ ] A missing or invalid `X-Real-IP` value counts under one shared key, so it fails closed, as in ADR 0007.
- [ ] Without `--trust-proxy-client-ip`, or with the off switch set, signups are not limited per client and the counter storage isn't written. Existing behaviour is unchanged.
- [ ] One Terraform variable, `true` by default, is an off switch for production. With `true`, the app container's command and environment are exactly as before this change. With `false`, the only difference is one environment setting that turns the per-client mode off. Terraform can't turn the mode on. A Terraform test proves all three.
- [ ] A configuration test fails if the production proxy is missing `proxy_set_header X-Real-IP $remote_addr`, `set_real_ip_from 172.16.0.0/12` or `real_ip_recursive off`.
- [ ] An offline test sends a request with client-supplied forged `X-Real-IP` and `X-Forwarded-For` headers through the production proxy configuration and shows that the backend receives the address the load balancer appended.
- [ ] The production load balancer is pinned to the `X-Forwarded-For` append mode. A Terraform test fails if the mode is missing or different.
- [ ] The production proxy's existing per-address rate limits, the `auth` zone (10 requests per minute, burst 10) and the general zone, stay unchanged. So do its security headers.
- [ ] ADR 0007 is superseded by a new ADR. The new ADR records shared database counters, production enablement, the off switch, the in-memory limiter's remaining role, the proxy-consistency rule, rollback safety and the account-write coordination used by cleanup.
- [ ] The production runbook documents the release order, the live check with test-domain or owner-mailbox addresses and a unique run identifier, the step that deletes the test accounts afterwards, and the rollback (set the variable to `false` and redeploy).
- [ ] Behind a proxy that doesn't override `X-Real-IP` (for example an older proxy image), a request whose `X-Real-IP` is missing, invalid or differs from the load balancer's last `X-Forwarded-For` entry counts against the quota of that last address as well. So one client address gets at most 5 successful signups per hour in total, whether its requests carry a matching, forged or missing `X-Real-IP`. A test that mixes matched and mismatched requests from one client address gets five `201`, then `429`.
- [ ] A rollback to a release older than this change, including the deploy workflow's automatic rollback that reuses the current Terraform inputs, runs without the per-client mode. The mode is on only when the app image and the proxy image of the same release both carry this change. A test pins that both images come from the same release and that Terraform can't enable the mode.
- [ ] CI runs the PostgreSQL limiter, account-write coordination and cleanup tests with the pinned production PostgreSQL driver on CPython 3.13, and runs the proxy image test. CI fails if any of these tests is skipped.
- [ ] Cleanup deletes only accounts the current live check created: emails that carry the run's unique identifier, returned `201` and were created after the run started. The account must have no rows in any account-owned table, including product facts saved under its profile keys without a profile row, all checked inside the deletion transaction. If any listed account is not eligible, or the database has an account-owned table the tool doesn't know, nothing is deleted. A pre-existing account on the same domain, including one that returned `409`, is preserved. Tests prove this on SQLite and on PostgreSQL, including orphaned product facts and each other account-owned table.
- [ ] Writes that create rows for an account and cleanup can't interleave. This covers sign-in sessions, verification codes, referral codes, billing and free-check rows, trial reminders and product data. Such a write either commits before cleanup checks eligibility, in which case cleanup refuses or deletes those rows with the account, or finds the account gone and writes nothing. No orphaned account rows remain. Concurrent tests cover both orders for each group of writers on SQLite and on PostgreSQL.
- [ ] In the database that holds the users, a write for an account that no longer exists is refused. A request gets `401`, a background job skips that account, and no verification code is issued for an email without an account. Writes for existing accounts and for the server's own product behave as before. So do stores used in a database without a users table.
- [ ] A sign-in whose password was checked against an account that is deleted and replaced by a new signup with the same email before the session is written gets `401` and no session is created. A test proves this interleaving on SQLite and on PostgreSQL.

## Out of scope

- The production release and the live check itself. The Platform, SRE & Load Lead does both after separate owner approval. Until the live output is attached, the PR uses `Refs #302`.
- Changing the limit of 5 signups per client per hour, or making it configurable.
- Per-client limits for login, password, verification or other endpoints. RT-1 already covers sign-in and password-change failures.
- CAPTCHA, email-domain blocklists or other anti-abuse measures.
- Changing DEV's proxy or DEV's enablement, beyond what the shared counter storage needs to keep DEV working.
- Changes to the deploy workflow's rollback logic.
- General account deletion for users, foreign keys between tables, cleaning orphaned rows that already exist, and cleanup across several database files.
- IPv6 support on the load balancer, or changes to its listeners and certificates.

## Constraints

- Security: only an address the trusted proxy derived from the load balancer's private range is ever counted on its own. The backend never takes the client key from `X-Forwarded-For` alone or from any other client-controlled header without also counting the load balancer's address. Any part that's missing or misconfigured must fail closed: a shared or combined counter, never unlimited.
- Rollback safety: the per-client mode travels with the image pair of one release. Configuration can only turn it off.
- Correctness under concurrency: admission and account creation are one atomic database transaction. Account-row creation and cleanup are serialized on the account's user row, always after any database-wide write lock the transaction takes. A session is issued only to the account whose password was checked.
- Deployment layout: the server opens every store on one database, PostgreSQL in production and one SQLite file locally. Coordination applies in the database that holds `users`. Cleanup is supported only on such a single database, and it refuses otherwise.
- Login throttling rows keyed by email are written for any address, registered or not. They expire on their own and are not account data. Cleanup deletes them for the listed emails but doesn't guard them.
- Privacy: stored client keys are IPv4 addresses or IPv6 `/64` prefixes. They are kept no longer than the rolling window plus pruning, and they never appear in API responses, logs or analytics.
- Compatibility: the migration is additive and safe to apply while the previous release is still serving. A rollback to the previous image, or switching the mode off, must not need a schema rollback. SQLite and PostgreSQL behave the same. Accounts are never deleted outside the cleanup tool, so the new refusal of writes for deleted accounts doesn't change behaviour for anyone else.
- The in-memory limiter is used only when a caller injects it explicitly. Production must never silently fall back to per-instance counting.
- The rate stays 5 successful signups per client per rolling hour, then HTTP `429` with the existing error format.
- Project conventions: the repository workflow (Issue → branch → PR), lowercase "earsburning", and only role names in repository documents. Existing tests and fixtures are not modified.
- Live production checks use only test-domain or owner-mailbox addresses, and the test accounts are deleted afterwards.
