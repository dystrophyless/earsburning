### redteam-tests
- **Goal:** Write the RT-1 and RT-2 reproduction and regression tests first. They land as the first commit on the branch. Against `main` 30ecb07 they must fail: RT-1 cases fail by assertion, and RT-2 cases may error because the new interfaces don't exist yet. Record the exact failing output for the PR. Don't touch production code.
- **Imports:** at module level, import only names that already exist (`Auth`, `Locked`, `handler`, `Store`, `discover.db`). Import `SignupLimiter` and `SignupLimited` inside the tests that need them, so the RT-1 tests can still run and fail on `main`.
- **Interfaces to test against, from the accepted plan:**
  - `Auth(path, clock=time.time, signup_limiter=None)`.
  - `Auth.signup(email, password, attribution=None, client=None)`. It raises:
    - `ValueError` for invalid input, without using a slot;
    - `SignupLimited` (a subclass of `Locked`) when the client's 5-per-3600-s quota is used up;
    - `KeyError` when the email is taken, after releasing the slot.
  - `discover.auth.SignupLimiter(limit=5, window=3600, clock=time.monotonic)` with `reserve(key) -> bool` and `release(key)`.
  - `handler(..., trust_client_ip=False)`. In trust mode the client key comes from the `X-Real-IP` header: an IPv4 address as-is, an IPv6 address as its `/64`, and a missing or invalid value as one shared key. Signup over the limit returns 429 `{"error": "Too many attempts, try again later"}` with no `Set-Cookie`.
  - `login` and `change_password` keep their signatures. At most `LOCK_FAILURES` (5) password checks per email per `LOCK_SECONDS`.
- **Test technique:**
  - Count password checks by patching `discover.auth._hash` with a wrapper that counts calls and sleeps about 30 ms.
  - Start 20–30 threads together with `threading.Barrier`.
  - Use a temporary SQLite file.
  - Serve HTTP with `ThreadingHTTPServer` on 127.0.0.1 port 0, the same pattern as `discover/test_auth_http.py`.
  - Repeat the RT-1 cases in a Postgres class that is skipped unless `EB_TEST_DATABASE_URL` names a disposable database. Drop only the auth tables first, as `discover/test_postgres.py` does.
- **Files:** `discover/test_redteam_regression.py`
- **Depends:** none
- **Criteria:** 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14
- **Tests:**
  - 30 parallel wrong logins for an existing email: exactly 5 hash calls, 25 `Locked`. Over HTTP: 5×401 and 25×429.
  - A correct login after 3 failures succeeds and resets the count. A correct login while locked raises `Locked`, which is 429 over HTTP.
  - 30 parallel logins for an unknown email: 5 checks, then `Locked`.
  - 30 parallel wrong `change_password` calls: 5 checks, 25 `Locked`.
  - A correct password change after 2 failures succeeds and revokes other sessions.
  - Postgres variant of the RT-1 cases (skipped without a database).
  - Trust mode, one `X-Real-IP`: 5×201, then 429 with no cookie, and the user count goes up by 5.
  - Trust mode: 20 parallel signups from one client create exactly 5 accounts.
  - Trust mode: a second client still gets 201. After the fake limiter clock moves forward by 3600 s, the first client gets 201 again.
  - An invalid email, a short password and a taken email don't use up slots. Five valid signups still succeed after them.
  - Trust mode: rotating a client-supplied `X-Forwarded-For` while `X-Real-IP` stays the same still gives 429 on the 6th signup.
  - Trust mode: with no `X-Real-IP`, and with `X-Real-IP: not-an-ip`, requests share one bucket and the 6th gets 429.
  - Trust off (the default): 6 or more signups from one client all return 201.

### auth-fix
- **Goal:** Make every `redteam-tests` case pass without editing that test file. The fix is a later commit than the tests.
- **`discover/auth.py`, RT-1:** add one shared failure-slot helper and use it in both `login` and `change_password`:
  - Open a connection with `connect(path, isolation_level=None)` and run `BEGIN IMMEDIATE`. That maps to SQLite's write lock and to the PostgreSQL advisory lock in `discover/db.py`.
  - Count the failures for the email in the window. If there are 5 or more, roll back and raise `Locked`.
  - Otherwise prune expired rows, insert the failure row as a reservation, and commit.
  - Run the PBKDF2 check outside the transaction. Unknown emails still spend the dummy hash.
  - On success, a second short `BEGIN IMMEDIATE` transaction deletes the email's failures. Login then creates the session. Password change then updates salt and hash and revokes the other sessions.
  - On a wrong password, nothing more is done.
  - No schema change. Keep the public return values and exceptions.
- **`discover/auth.py`, RT-2:**
  - Add `SignupLimiter(limit=5, window=3600, clock=time.monotonic)`: thread-safe, in memory, rolling window, `reserve(key) -> bool` and `release(key)`.
  - Add `class SignupLimited(Locked)`.
  - Change the constructor to `Auth(path, clock=time.time, signup_limiter=None)`, defaulting to `SignupLimiter()`.
  - Add `signup(..., client=None)`. With `client=None`, behaviour is unchanged. Otherwise validate the input first, then reserve a slot or raise `SignupLimited`, and release the slot before raising `KeyError` for a taken email.
- **`discover/__main__.py`**, only these changes:
  - Add the CLI flag `--trust-proxy-client-ip` (`store_true`, help "limit signups per client using X-Real-IP from a trusted proxy") and pass it to `handler(..., trust_client_ip=args.trust_proxy_client_ip)`.
  - In trust mode, build the client key from `X-Real-IP` with `ipaddress`: IPv4 as-is, IPv6 as its `/64` network string, and `"unknown"` for a missing or invalid value. Pass `client=` to `auth.signup` only in trust mode.
  - Catch `Locked` from signup and return 429 `{"error": "Too many attempts, try again later"}` with no cookie.
- **Files:** `discover/auth.py`, `discover/__main__.py`
- **Depends:** redteam-tests
- **Criteria:** 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14
- **Tests:** No new tests. Run `python -B -m unittest discover.test_redteam_regression`, the existing suite with `python -B -m unittest discover -s discover -t .` (including `discover.test_auth` and `discover.test_auth_http`, unchanged), and the AGENTS.md `ruff check` command. Run the Postgres variant only when `EB_TEST_DATABASE_URL` is available, and otherwise report it as skipped. Show that `git diff <tests-commit>..HEAD -- discover/test_redteam_regression.py` is empty.

### standing-dev
- **Goal:** Make DEV forward a trusted client address, turn on the trust mode, and lock in `/healthz` routing with strict smoke checks.
- **`infra/standing/nginx.conf`:**
  - Add `real_ip_header X-Forwarded-For;`, `set_real_ip_from 172.16.0.0/12;` and `real_ip_recursive off;`, so nginx uses only the last entry, which the load balancer appends.
  - Add `proxy_set_header X-Real-IP $remote_addr;` at server level, next to the existing `Host` line. There must be no `proxy_set_header` inside any location, or inheritance stops.
  - Leave `location = /healthz { proxy_pass http://127.0.0.1:8767; }` as it is.
- **`infra/standing/Dockerfile`:** add `--trust-proxy-client-ip` to the web `ENTRYPOINT`.
- **`infra/standing/deploy.py` `smoke(sha)`:** `/healthz` must have status 200, a `Content-Type` starting with `text/plain`, a body equal to `ok` after stripping whitespace, and the existing URL and `X-Preview-SHA` checks. `/` keeps its current checks. Any failure raises `RuntimeError("Wrong live revision")`, as today.
- **`infra/standing/smoke.py` `PROBE`:** the proxy `/healthz` probe also requires `text/plain` and an `ok` body.
- **`infra/standing/test_staging.py`:** the owner required this file. Add new test methods or classes only, and don't change the existing ones.
- **Files:** `infra/standing/nginx.conf`, `infra/standing/Dockerfile`, `infra/standing/deploy.py`, `infra/standing/smoke.py`, `infra/standing/test_staging.py`
- **Depends:** none
- **Criteria:** 12, 15, 16, 17
- **Tests:**
  - nginx config check:
    - the `location = /healthz` block contains exactly `proxy_pass http://127.0.0.1:8767;` and no `rewrite`, `return`, `try_files` or `alias`;
    - real-IP is set up with `X-Forwarded-For`, recursion off and a trusted range other than `0.0.0.0/0`;
    - `proxy_set_header X-Real-IP $remote_addr` is at server level, and no location has a `proxy_set_header`.
  - The DEV `Dockerfile` entrypoint contains `--trust-proxy-client-ip`.
  - `deploy.smoke` with `urllib.request.urlopen` patched:
    - a 200 HTML `/healthz` raises;
    - a 200 `text/plain` `/healthz` whose body isn't `ok` raises;
    - a wrong SHA raises;
    - a 200 `text/plain` `ok` with the correct SHA passes.
  - `smoke.PROBE` checks the content type and the `ok` body.
  - Run with `python -B -m unittest infra.standing.test_staging infra.standing.test_deploy`.

### pr-evidence
- **Goal:** Collect the evidence and owner checklists for the PR body. This task has no repository edits.
  1. On the fixed branch head, run `python -I .agents/skills/eb-redteam-qa/scripts/probe_discover.py <worktree>` and its validator. Paste the output verbatim. The RT-1 parallel-login probe must pass. Report the RT-2 probe exactly as measured, with a note that the harness starts the server without `--trust-proxy-client-ip`, so RT-2 is proven by the regression tests and the DEV check instead.
  2. Write an exact operator checklist:
     - deploy the PR head to DEV through the existing workflow;
     - run `curl -i https://dev.earsburning.app/healthz` and expect `200`, `Content-Type: text/plain; charset=utf-8`, body `ok` and `X-Preview-SHA` equal to the head SHA;
     - run a loop of 6 signups from one machine with rotating `X-Forwarded-For` values and unique emails, and expect five `201` then `429`.

     Leave the result fields empty until the owner's real output arrives.
  3. Add a "Remaining risk" section. It states that RT-2 is still open in production and names the follow-up: the production proxy sends `X-Real-IP`, and production starts the backend with `--trust-proxy-client-ip`.
  4. Include the failing-test output from the `redteam-tests` commit.
- **Files:** none (PR body only)
- **Depends:** redteam-tests, auth-fix, standing-dev
- **Criteria:** 1, 18, 19, 20
- **Tests:** None new. The validator for the red-team report must accept the re-run output.
