UI: none

## Approach

Three independent fixes on top of `main` 30ecb07, in test-first order. Each reproduction test is committed before its fix.

1. **RT-1: reserve a failure slot before checking the password.** Today `login` and `change_password` count failures, run the slow PBKDF2 check, and record the failure afterwards. All of this happens inside an implicit SQLite transaction that only starts at the first write, so parallel requests all read the same count of 0. The fix adds one shared helper in `discover/auth.py`:
   - Open a connection with `isolation_level=None` and run `BEGIN IMMEDIATE`. This already maps to SQLite's database write lock and to PostgreSQL's transaction advisory lock (`WRITE_LOCK`) in `discover/db.py`, and `feed.py`, `facts.py` and others use the same pattern.
   - Count the failures in the window. If there are 5 or more, roll back and raise `Locked`.
   - Otherwise prune expired rows, insert the failure row now as a reservation, and commit.
   - Run the PBKDF2 check **outside** the transaction, so the global write lock is never held during the about-100 ms hash.
   - On success, a second short `BEGIN IMMEDIATE` transaction deletes that email's failures, which releases the reservation. Login then creates the session. Password change updates salt and hash and revokes other sessions.
   - On a wrong password, nothing more is done because the reservation already counts as the failure.

   Unknown emails take the same path and still spend the dummy hash, so timing stays the same. Postgres needs no schema change, because the `login_failures` table is reused.

2. **RT-2: per-client signup limit, used only when the trust setting is on.**
   - `discover/auth.py` gets a thread-safe in-memory `SignupLimiter`: a rolling window of 5 signups per 3600 s per client key. It reserves a slot when called (`reserve(key) -> bool`) and has `release(key)`.
   - `Auth.signup` gets an optional `client` argument. When `client` is `None` (the default, and production), behaviour is exactly as today.
   - When `client` is given, input is validated first, so a 400 never uses up a slot. Then a slot is reserved. If none is left, `SignupLimited` is raised (a subclass of `Locked`). If the email is taken, the slot is released before `KeyError` is raised, so a 409 never uses up a slot.
   - The reservation happens under the limiter's lock and before the account insert, so 20 parallel signups create at most 5 accounts.
   - Choosing in-memory storage needs no schema migration and matches `reply.Limiter`. DEV runs one task, so per-process state is enough. See the ADR.
   - `discover/__main__.py` gets a new flag `--trust-proxy-client-ip`, which `main()` passes as `handler(..., trust_client_ip=False)`. In trust mode, the handler reads `X-Real-IP` and builds the client key with `ipaddress`:
     - an IPv4 address is used as-is;
     - an IPv6 address is reduced to its `/64` network, so one client cannot rotate addresses inside its own block;
     - a missing or invalid value becomes the single shared key `"unknown"`, so it fails closed.

     It passes `client=` only in trust mode, and maps `Locked`/`SignupLimited` from signup to 429 `{"error": "Too many attempts, try again later"}` with no cookie.
   - `infra/standing/Dockerfile` adds `--trust-proxy-client-ip` to the DEV web entrypoint.
   - `infra/standing/nginx.conf` adds `real_ip_header X-Forwarded-For;`, `set_real_ip_from 172.16.0.0/12;` (the default VPC holding the pilot load balancer, the same range production's proxy trusts) and `real_ip_recursive off;`. It also sets `proxy_set_header X-Real-IP $remote_addr;` at server level, next to `Host`, so both locations inherit it.
     - With recursion off, nginx takes only the last `X-Forwarded-For` entry. That entry is the one the load balancer appends (append mode is the load balancer's default and is not overridden in `infra/pilot`). Values the client supplies earlier in the header are ignored.
     - `proxy_set_header` always overwrites any `X-Real-IP` the client sent.
     - The DEV security group already accepts port 8080 only from the load balancer.
   - Production (`infra/app/`) is untouched: no flag, so no limit and no change.

3. **DEV `/healthz`.** `main` already routes it correctly (commit `02ad2a7` removed the trailing `/` that rewrote it to `/`). Live DEV still runs `9ac6028`, from before that fix, which is why it returns HTML. This track locks the routing in with a test and makes the smoke checks strict:
   - `infra/standing/deploy.py` `smoke(sha)`: `/healthz` must answer 200 with a `Content-Type` that starts with `text/plain` and a body equal to `ok` after stripping whitespace, plus the existing URL and `X-Preview-SHA` checks. `/` keeps its current checks. Any mismatch raises `RuntimeError("Wrong live revision")`, as today, so the rollout stops and the existing rollback path runs.
   - `infra/standing/smoke.py` `PROBE`: the proxy `/healthz` probe also requires `text/plain` and an `ok` body, so a local image that serves HTML fails before deploy.

## Files to change and why

| File | Change |
|---|---|
| `discover/test_redteam_regression.py` (new) | Reproduction and regression tests for RT-1 and RT-2, at both the store level and the HTTP level. A Postgres variant is skipped unless `EB_TEST_DATABASE_URL` is set. |
| `discover/auth.py` | Shared failure-slot helper used by `login` and `change_password`. Adds `SignupLimiter`, `SignupLimited(Locked)`, `signup(..., client=None)` and a `signup_limiter` constructor argument. |
| `discover/__main__.py` | Adds the `--trust-proxy-client-ip` flag, the `trust_client_ip` handler argument, the client key from `X-Real-IP`, and the 429 on signup. Nothing else. |
| `infra/standing/nginx.conf` | Real-IP from the load balancer's last `X-Forwarded-For` entry, and `X-Real-IP` set for the backend. `/healthz` stays unchanged. |
| `infra/standing/Dockerfile` | Turns on the trust flag for DEV. |
| `infra/standing/deploy.py` | Strict `/healthz` smoke check. |
| `infra/standing/smoke.py` | Strict local `/healthz` probe. |
| `infra/standing/test_staging.py` | New test methods only. Existing ones stay unchanged. |

Not changed: `infra/app/**`, `infra/pilot/**`, migrations, the probe harness, `docs/agents/redteam-report.md`, `docs/HANDOFF.md`.

## Shared interfaces

- `discover/auth.py`
  - `class SignupLimited(Locked)`. It is raised only by `signup` when `client` is given and the client's quota is used up.
  - `class SignupLimiter(limit=5, window=3600, clock=time.monotonic)` with `reserve(key: str) -> bool` and `release(key: str) -> None`. It is thread-safe and holds only per-process memory.
  - `Auth(path, clock=time.time, signup_limiter=None)`. When `signup_limiter` is `None`, `SignupLimiter()` is used.
  - `Auth.signup(email, password, attribution=None, client: str | None = None) -> (email, token)`. It raises:
    - `ValueError` for invalid input, without using a slot;
    - `SignupLimited` when the quota is used up;
    - `KeyError` when the email is taken, after releasing the slot.
  - `Auth.login(email, password)` and `Auth.change_password(token, current, new)` keep their signatures, return values and exceptions. Only the guarantee changes: at most `LOCK_FAILURES` password checks per email in `LOCK_SECONDS`, under any concurrency.
- `discover/__main__.py`
  - `handler(..., trust_client_ip: bool = False)`.
  - CLI flag `--trust-proxy-client-ip` (`store_true`), help text: "limit signups per client using X-Real-IP from a trusted proxy".
  - Signup over HTTP: `201` as today, `400` and `409` as today, and the new `429 {"error": "Too many attempts, try again later"}` with no `Set-Cookie`. It applies only in trust mode.
- `infra/standing/deploy.py` `smoke(sha)`: same signature, stricter `/healthz` check, same `RuntimeError` on failure.

## Risks and edge cases

- **SQLite lock contention.** 30 parallel `BEGIN IMMEDIATE` calls wait up to `sqlite3`'s default 5 s busy timeout. That is enough, because each transaction does a count and an insert, and the hash runs outside it. On PostgreSQL the global advisory lock is also held only for those short statements.
- **A success clears all failures for the email**, including reservations from parallel wrong attempts. That keeps today's meaning (a correct password resets the counter). The criterion tests use wrong passwords only, so the guarantee they check stays strict.
- **No orphaned reservations.** If the process dies between the reservation and the hash, the reservation simply counts as a failure until it expires. That is safe.
- **Reproduction tests on `main` will error rather than assert-fail for RT-2**, because `signup(client=...)` and `handler(trust_client_ip=...)` don't exist there. That still counts as failing. The PR records the exact output. The RT-1 tests fail by assertion on `main`.
- **Reliable RT-1 reproduction.** The tests wrap `discover.auth._hash` with a counter and a short sleep of about 30 ms, and start threads together with `threading.Barrier`. On `main` this produces far more than 5 checks every time. After the fix it produces exactly 5.
- **Probe harness.** The red-team probe starts the server without the trust flag, so its RT-2 probe will still report FAIL. The PR reports that verbatim, as the specification requires.
- **The proxy trust range** `172.16.0.0/12` assumes the pilot load balancer sits in the default VPC (`infra/pilot/network.tf` uses `default = true`, and the default VPC is `172.31.0.0/16`). If the load balancer moves to a different VPC range, DEV fails closed to the shared `"unknown"` key… actually it would trust nothing, so `$remote_addr` becomes the load balancer's own address. All clients would then share one key, which is again fail-closed and never unlimited.
- **Inheritance of `proxy_set_header`.** It must stay at server level, with no `proxy_set_header` inside the locations. Otherwise inheritance stops. A test checks this.
- **Per-process limiter.** A restart resets the signup counters, and several tasks would each allow 5. This is acceptable for one-task DEV and is recorded in the ADR.

## Verification per criterion

1. Commit 1 adds only `discover/test_redteam_regression.py`. Run `python -B -m unittest discover.test_redteam_regression` on that commit and record the failures and errors in the PR.
2. On the fix commits, the same command passes, and `git diff <commit1>..HEAD -- discover/test_redteam_regression.py` is empty.
3. Store-level and HTTP tests: 30 threads send wrong passwords for an existing email. The `_hash` counter reads 5, there are 5 failures and 25 `Locked` results, and over HTTP that is 5×401 and 25×429.
4. Tests: a correct password after 3 failures signs in and the count resets to 0. A correct password while locked returns `Locked` / 429.
5. Test: 30 parallel attempts for an unknown email give 5 dummy-hash checks, then `Locked`.
6. Test: 30 parallel `change_password` calls with a wrong current password give 5 checks and 25 `Locked`. Another test: a correct change after 2 failures succeeds and revokes other sessions.
7. SQLite runs locally. The Postgres variant (the same RT-1 cases) runs when `EB_TEST_DATABASE_URL` is set. Otherwise the PR says it was skipped.
8. HTTP test in trust mode with `X-Real-IP: 198.51.100.7`: 5×201, then the 6th is 429 with no `Set-Cookie`, and the user count increases by 5.
9. Test: 20 parallel signups with different emails from one client give exactly 5 accounts, and the rest get 429.
10. Test: a second client still gets 201 while the first is limited. After the injected clock moves forward by 3600 s, the first client gets 201 again.
11. Test: an invalid email, a short password and a taken email do not use up slots. After them, 5 valid signups still succeed.
12. nginx config test: `real_ip_header X-Forwarded-For`, `real_ip_recursive off` (or absent), `set_real_ip_from` is not `0.0.0.0/0`, `proxy_set_header X-Real-IP $remote_addr` is at server level, and there is no `proxy_set_header` in any location. HTTP test in trust mode: rotating a client-supplied `X-Forwarded-For` while `X-Real-IP` stays the same still gives 429 on the 6th signup. The live DEV check (6 signups from one machine with rotating `X-Forwarded-For`) is in the operator checklist.
13. Tests in trust mode: with no `X-Real-IP` and with `X-Real-IP: not-an-ip`, requests share one bucket and the 6th gets 429.
14. Test: without the trust flag, 6 or more signups from one client all return 201. `python -B -m unittest discover.test_auth discover.test_auth_http` passes unchanged, as does the full `discover` suite.
15. A test in `test_staging.py` asserts that the DEV `Dockerfile` entrypoint contains `--trust-proxy-client-ip`, plus the nginx checks from 12.
16. `test_staging.py` test: parse the `location = /healthz` block. It must contain exactly `proxy_pass http://127.0.0.1:8767;` (no URI part) and no `rewrite`, `return`, `try_files` or `alias`. Mutation check by hand: adding a trailing `/` makes the test fail.
17. `test_staging.py` tests patch `urllib.request.urlopen` in `deploy.smoke`:
    - a 200 HTML `/healthz` raises `RuntimeError`;
    - a 200 `text/plain` `/healthz` whose body is not `ok` raises;
    - a 200 `text/plain` `ok` `/healthz` with the correct SHA passes;
    - a wrong SHA raises.

    The `smoke.PROBE` text is asserted to check content type and body.
18. Run `python -I .agents/skills/eb-redteam-qa/scripts/probe_discover.py <worktree>` on the fixed head and paste the output and validator result verbatim. The RT-1 probe must pass. The RT-2 probe is reported as measured, with the note about the trust flag.
19. The PR body holds the operator checklist:
    - deploy the PR head to DEV through the existing workflow;
    - run `curl -i https://dev.earsburning.app/healthz` and expect `200`, `Content-Type: text/plain; charset=utf-8`, body `ok` and `X-Preview-SHA: <head sha>`;
    - run `for i in 1 2 3 4 5 6; do curl -s -o /dev/null -w '%{http_code}\n' -H 'Content-Type: application/json' -H "X-Forwarded-For: 203.0.113.$i" -d "{\"email\":\"rt2-$i-<random>@example.com\",\"password\":\"correct horse 1\"}" https://dev.earsburning.app/api/auth/signup; done` and expect five `201` then `429`.

    The results are added only from the owner's real output.
20. The PR body has a "Remaining risk" section. It says RT-2 is still open in production and names the follow-up: production proxy (`infra/app/nginx.conf`) sends `X-Real-IP`, and production starts the backend with `--trust-proxy-client-ip`.

Checks to run: the `ruff check` command from AGENTS.md, and `python -B -m unittest discover -s discover -t .` plus `python -B -m unittest infra.standing.test_staging infra.standing.test_deploy` from the repository root.
