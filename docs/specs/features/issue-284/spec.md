## Goal

The people running earsburning need three things fixed. Today, 30 parallel wrong-password requests lead to 12–15 password checks on one email before the lock applies, against a limit of 5 (red-team finding RT-1). One client can also register any number of accounts, which multiplies quotas that are counted per account (RT-2). And `https://dev.earsburning.app/healthz` returns the app's HTML page with status 200, so DEV health checks pass even when the backend health check isn't being reached.

After this change:
- Sign-in and password change check a wrong password at most 5 times per email in the 15-minute window, even under parallel requests, on both supported databases.
- When the backend is started with an explicit setting to trust the proxy's client address, it creates at most 5 accounts per client per rolling hour and answers 429 after that. A client cannot get around this by sending its own forwarding headers.
- DEV routes `/healthz` to the backend health check. The DEV smoke check rejects an HTML 200, so a stale or misrouted image can no longer pass.
- Development follows test-first order. The failing reproduction tests land before the fix, and the red-team probe is re-run on the fixed code.

Production behaviour is unchanged in this track, so RT-2 stays open in production until a follow-up changes the production proxy.

## Acceptance criteria

- [ ] The branch history has a commit with reproduction tests in `discover/test_redteam_regression.py` for RT-1 and RT-2. That commit comes before any fix commit, and those tests fail on that commit, which is based on `main` 30ecb07. The PR records the failing output.
- [ ] The fix to `discover/auth.py` comes in a later commit, and the same tests pass there without any change to the test file.
- [ ] Sign-in, RT-1: with 30 or more parallel wrong-password sign-in requests for one existing email, the password is checked at most 5 times in the 15-minute window. Every other request gets the lock response (429 over HTTP).
- [ ] Sign-in, RT-1 negative case: a correct password after fewer than 5 failures still signs in and clears that email's failures. A correct password during the lock is still refused with 429.
- [ ] Sign-in, RT-1: a sign-in request for an email with no account goes through the same limit. Parallel requests for an unknown email are also limited to 5 checks.
- [ ] Password change: parallel wrong current-password attempts from a valid session are limited to 5 checks, using the same counter as sign-in. A correct current password after fewer than 5 failures still changes the password and revokes other sessions, as before.
- [ ] The failure limit holds under parallel requests on SQLite. The same tests run on Postgres when a Postgres test database is available. If none is available, the PR says the Postgres run was not done, and no result is claimed.
- [ ] Signup, RT-2, with the trust setting on: one client can create 5 accounts in a rolling hour. The 6th attempt in that hour gets 429 with the message "Too many attempts, try again later" and creates no account, no session and no cookie.
- [ ] Signup, RT-2, with the trust setting on: 20 parallel signups with different emails from one client create at most 5 accounts.
- [ ] Signup, RT-2 negative case: a different client can still sign up while the first client is limited. The first client can sign up again once the hour has passed.
- [ ] Signup, RT-2: attempts rejected as invalid input (400) or a taken email (409) do not use up the client's 5 signups.
- [ ] Signup, RT-2 bypass case: a client that sends its own varying `X-Forwarded-For` values through the DEV proxy is still counted as one client and gets 429 on the 6th signup.
- [ ] Signup, RT-2 fail-closed case: if the trust setting is on but a request arrives without a valid client address from the proxy, it is never let through unlimited. All such requests share one limited counter.
- [ ] Signup with the trust setting off, the default and production behaviour: signup behaves exactly as on 30ecb07, and 6 or more signups from one client all succeed. Existing auth and HTTP tests pass unchanged.
- [ ] DEV turns the trust setting on. The DEV proxy sends the backend a client address that comes only from its own trusted proxy chain, never from a value the client supplied.
- [ ] A test in `infra/standing/test_staging.py` fails if the DEV proxy rewrites `/healthz` to another path or sends it anywhere other than the backend health check.
- [ ] The DEV smoke check passes `/healthz` only when it returns status 200, a `text/plain` content type, a body of `ok` and the expected revision. A test shows that a 200 response with an HTML page fails the check.
- [ ] The `eb-redteam-qa` probe is re-run on the fixed branch head, and the PR records its output and validator result verbatim. The RT-1 parallel-login probe passes. The RT-2 probe result is reported exactly as measured, with a note that the probe harness starts the server without the trust setting. The RT-2 fix is shown instead by the regression tests and the DEV check.
- [ ] The PR includes an exact operator checklist for the owner:
  - deploy the PR head to DEV
  - run `curl -i https://dev.earsburning.app/healthz` and expect status 200, a `text/plain` content type, a body of `ok` and an `X-Preview-SHA` equal to the deployed commit
  - run a 6-signup check from one client against DEV and expect 429 on the 6th

  The live results are added only from the owner's real output.
- [ ] The PR says plainly that RT-2 is still open in production and names a follow-up to send the trusted client address from the production proxy.

## Out of scope

- RT-3: a known email can be locked for 15 minutes by someone else (lockout as denial of service).
- Any change to the production proxy (`infra/app/`), the production service or the production deploy. Turning on the trust setting in production is a follow-up.
- Running the DEV deploy, live load runs or production promotion. Those are owner actions, and this track delivers checklists only.
- Changing the red-team probe harness, `docs/agents/redteam-report.md` or `docs/HANDOFF.md`.
- Email verification changes, the DNS-rebinding observation and billing or model endpoint probing from the red-team report.
- Changing the lock length (15 minutes), the failure limit (5) or the per-account reply and draft limiters.

## Constraints

- Owner-required file boundary: `discover/auth.py`, `discover/test_redteam_regression.py` and `infra/standing/**`, including `infra/standing/nginx.conf` and `infra/standing/test_staging.py`. `discover/__main__.py` may be changed only to pass the client address to signup, turn the trust setting on and answer 429. The new regression file `discover/test_signup_reservation.py` was added with the orchestrator's approval during QA. Existing tests outside `infra/standing/test_staging.py` are not modified.
- Owner-required labels: `security`, `bug`, `infra`, `integration-test`.
- Test-first order is mandatory: failing reproduction tests first, then the fix, then the red-team re-run.
- The failure limit must hold on SQLite and Postgres. It must not depend on in-process locking alone where the database can enforce it. Sign-in for unknown emails must take about as long as for known ones, as it does today.
- The client address is trusted only from the proxy chain: the DEV load balancer, then the DEV proxy. A value supplied by the client in `X-Forwarded-For` or a similar header must never change the client identity or reset a limit.
- The trust setting is off by default and must be turned on explicitly. With it off, behaviour is the same as before the change.
- Error replies must not show whether an email exists, the remaining quota or internal details. Rate-limit replies use status 429 and the existing "Too many attempts, try again later" message.
- Never invent metrics, red-team output, curl output, Postgres results or live DEV results. Anything that needs an owner action stays pending in the PR until real output is provided.
- `docs/HANDOFF.md` is not edited in this track. Repository text uses role names only.
