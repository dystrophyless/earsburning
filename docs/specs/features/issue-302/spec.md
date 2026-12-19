## Goal

Anyone on the internet can open earsburning in production and sign up. Red-team finding RT-2 showed that one client can create any number of accounts. That multiplies every quota counted per account, such as reply and draft limits. #284 closed RT-2 on DEV only. Production still runs the backend without the per-client signup limit. Production also runs up to six app instances behind a load balancer, so a limit kept in each instance's memory would let one client sign up five times per instance.

After this change, production counts signups by the real client address. Its proxy takes that address from the load balancer, and the client can't forge it. The counters live in the shared database, so one client gets at most 5 successful signups per rolling hour, however many app instances run. Operators can switch the limit off with one configuration value and a redeploy. Nothing else about production behaviour changes.

## Acceptance criteria

- [ ] The production proxy sets `X-Real-IP $remote_addr` after resolving the real client address only from the load balancer's private range, with recursion off, like DEV.
- [ ] The production backend starts with `--trust-proxy-client-ip`; a Terraform or image test fails if either part is missing.
- [ ] A forged `X-Forwarded-For` header from the client cannot change the counted client.
- [ ] After release, six signups from one client with rotating `X-Forwarded-For` return five `201` and then `429`; the output is attached here.
- [ ] Existing tests pass and no production behavior other than the signup limit changes.
- [ ] Signup limit counters are stored in the application database. They work on PostgreSQL in production and on SQLite for local runs and tests. A schema migration with the next free number creates the storage, and both databases pass the migration checks.
- [ ] Two app instances that share one database together allow exactly 5 successful signups per client per rolling hour. The sixth returns `429` from whichever instance serves it. An automated test proves this on SQLite and on PostgreSQL.
- [ ] Concurrent signups from one client across instances can't exceed 5 successes per hour. A test fires at least 10 simultaneous signups for one client against a shared database and gets exactly 5 successes.
- [ ] A signup that fails after passing the limit check doesn't use up the client's quota. Examples are an already taken email or a database error. Invalid input is rejected before the limit is checked and isn't counted.
- [ ] Different clients have independent quotas. A sixth signup from a second client right after the first client is limited returns `201`.
- [ ] After the rolling hour passes, the client can sign up again, and expired counter rows are removed. A test with a controlled clock proves both.
- [ ] A missing or invalid `X-Real-IP` value counts under one shared key, so it fails closed, as in ADR 0007.
- [ ] Without `--trust-proxy-client-ip`, signups are not limited per client and the counter storage isn't written. Existing behaviour is unchanged.
- [ ] One Terraform variable, `true` by default, controls whether the production task definition command includes `--trust-proxy-client-ip`. A Terraform test fails if the default doesn't add the flag or if `false` doesn't remove it.
- [ ] A configuration test fails if the production proxy is missing `proxy_set_header X-Real-IP $remote_addr`, `set_real_ip_from 172.16.0.0/12` or `real_ip_recursive off`.
- [ ] An offline test sends a request with client-supplied forged `X-Real-IP` and `X-Forwarded-For` headers through the production proxy configuration and shows that the backend receives the address the load balancer appended.
- [ ] The production load balancer is pinned to the `X-Forwarded-For` append mode. A Terraform test fails if the mode is missing or different.
- [ ] The production proxy's existing per-address rate limits, the `auth` zone (10 requests per minute, burst 10) and the general zone, stay unchanged. So do its security headers.
- [ ] ADR 0007 is updated, or superseded by a new ADR, to record shared database counters, production enablement, the rollback switch and the in-memory limiter's remaining role or its removal.
- [ ] The production runbook documents the release order, the live check with test-domain or owner-mailbox addresses, the step that deletes the test accounts afterwards, and the rollback (set the variable to `false` and redeploy).

## Out of scope

- The production release and the live check itself. The Platform, SRE & Load Lead does both after separate owner approval. Until the live output is attached, the PR uses `Refs #302`.
- Changing the limit of 5 signups per client per hour, or making it configurable.
- Per-client limits for login, password, verification or other endpoints. RT-1 already covers sign-in and password-change failures.
- CAPTCHA, email-domain blocklists or other anti-abuse measures.
- Changing DEV's proxy or DEV's enablement, beyond what the shared counter storage needs to keep DEV working.
- IPv6 support on the load balancer, or changes to its listeners and certificates.

## Constraints

- Security: only an address the trusted proxy derived from the load balancer's private range is ever counted. The backend must never read the client key from `X-Forwarded-For` or from any client-controlled header in trusted mode. Any part that's missing or misconfigured must fail closed: one shared counter, never unlimited.
- Correctness under concurrency: the check and the increment are one atomic database operation, so no interleaving of instances or threads can exceed the limit. A failed signup's slot is released safely even when it races with other signups.
- Privacy: stored client keys are IPv4 addresses or IPv6 `/64` prefixes. They are kept no longer than the rolling window plus pruning, and they never appear in API responses, logs or analytics.
- Compatibility: the migration is additive and safe to apply while the previous release is still serving. A rollback to the previous image, or turning the variable off, must not need a schema rollback. SQLite and PostgreSQL behave the same.
- If the in-memory limiter is kept, the ADR names exactly when it is used. Otherwise it is removed. Production must never silently fall back to per-instance counting.
- The rate stays 5 successful signups per client per rolling hour, then HTTP `429` with the existing error format.
- Project conventions: the repository workflow (Issue → branch → PR), lowercase "earsburning", and only role names in repository documents. Existing tests are not modified.
- Live production checks use only test-domain or owner-mailbox addresses, and the test accounts are deleted afterwards.
