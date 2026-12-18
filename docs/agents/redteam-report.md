# Red-team report for PR #240

Target: [PR #240](https://github.com/dystrophyless/earsburning/pull/240), head `919b2c2da11455b5ddd802b4b59703056bfc5085` (URL-first onboarding redesign for #234).
Method: the [eb-redteam-qa](../../.agents/skills/eb-redteam-qa/SKILL.md) probe harness imported the PR head's Discover server, ran it on 127.0.0.1 with a throwaway SQLite file and sent the requests below. No production host, third-party host or real account was touched. The structured copy is [redteam-report.json](redteam-report.json); the validator accepted it (`OK: 32 probes, 3 findings`).

## Result

The PR introduces no new weakness in these classes. All 3 findings are in code the PR does not change (`discover/auth.py`, signup flow). They are follow-ups, not blockers for #240.

| ID | Class | Severity | Finding |
|---|---|---|---|
| RT-1 | race | medium | Login lock check and failure insert are separate steps, so parallel wrong passwords exceed the 5-failure limit (discover/auth.py lines 72-90) |
| RT-2 | rate-limit | medium | Signup has no per-client throttle, so per-account quotas (reply and draft limiters keyed by account) can be multiplied by registering accounts |
| RT-3 | rate-limit | low | Five wrong passwords from any client lock a known email for 15 minutes (availability) |

Observation for RT-1: two runs of the 30-parallel-login probe evaluated 12 and 15 wrong passwords before locking, against a limit of 5. The count varies with thread timing.

Not covered: the harness runs the default server without `--verify-email`, so RT-2 may be reduced when email verification is enabled in DEV. DNS rebinding between `pages.check_url` and the fetch in `discover/pages.py` was read, not exercised: the address is resolved once to be checked and again by the opener, which leaves a small window. Billing invoice IDs and the model-backed endpoints were not probed.

## Probes

| Class | Kind | Probe | Verdict | Evidence |
|---|---|---|---|---|
| IDOR | dynamic | bob reads alice data via /api/discover | PASS | status 404 |
| IDOR | dynamic | account query parameter on /api/discover is ignored | PASS | status 404 |
| IDOR | dynamic | bob reads alice data via /api/discover/product | PASS | status 404 |
| IDOR | dynamic | account query parameter on /api/discover/product is ignored | PASS | status 404 |
| IDOR | dynamic | bob reads alice data via /api/discover/profile | PASS | status 200 |
| IDOR | dynamic | account query parameter on /api/discover/profile is ignored | PASS | status 404 |
| IDOR | dynamic | bob reads alice data via /api/discover/signals | PASS | status 404 |
| IDOR | dynamic | account query parameter on /api/discover/signals is ignored | PASS | status 404 |
| IDOR | dynamic | anonymous request is refused | PASS | status 401 |
| IDOR | dynamic | forged session token is refused | PASS | status 401 |
| IDOR | dynamic | decision on another account's item id is not accepted | PASS | status 404 |
| IDOR | dynamic | state change with a foreign Host header is refused (DNS rebinding and CSRF) | PASS | status 403 |
| SQLi | dynamic | login with "' OR '1'='1" | PASS | status 401 |
| SQLi | dynamic | login with "a@b.co' --" | PASS | status 401 |
| SQLi | dynamic | login with "x@y.zz'); DROP TABLE users;--" | PASS | status 401 |
| SQLi | dynamic | product and phrase payload | PASS | status 200 |
| SQLi | dynamic | decision item id payload | PASS | status 404 |
| SQLi | dynamic | users table intact | PASS | 2 users before, 2 after |
| XSS | dynamic | stored payload comes back as application/json | PASS | application/json |
| XSS | dynamic | X-Content-Type-Options nosniff is set | PASS | nosniff |
| XSS | dynamic | Content-Security-Policy header on the app page | PASS | default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; object-src 'none' |
| race | dynamic | 20 parallel signups of one email create one account | PASS | statuses [201, 409], accepted 1 |
| race | dynamic | 30 parallel wrong logins respect the 5-failure lock | FAIL | 15 wrong-password attempts were evaluated, 15 were locked out |
| rate-limit | dynamic | correct password is refused while locked | PASS | status 429 |
| rate-limit | dynamic | email variant 'RACER@example.com' does not reset the lock | PASS | status 429 |
| rate-limit | dynamic | email variant ' racer@example.com ' does not reset the lock | PASS | status 429 |
| rate-limit | dynamic | rotating X-Forwarded-For does not reset the lock | PASS | status 429 |
| rate-limit | dynamic | anonymous attacker can lock a known victim email (availability) | FAIL | victim's own correct login returned 429 after 6 failures from another client |
| rate-limit | dynamic | account creation is throttled per client (per-account quotas cannot be multiplied) | FAIL | 60 of 60 signups from one client succeeded |
| XSS | review | Billing.tsx dangerouslySetInnerHTML receives only static pilot art | PASS | app/src/screens/Billing.tsx lines 240-251: html comes from constants, not API data |
| SQLi | review | String-built SQL in discover/*.py uses only internal constants | PASS | fit_cache._KEY, reddit_collect._add_column and reddit_sources column lists take no request input; every request value is a ? or %s parameter |
| IDOR | review | Session cookie is HttpOnly and SameSite=Strict | PASS | discover/__main__.py line 147 sets HttpOnly; SameSite=Strict; Secure behind --secure-cookies |

Re-run: check out the PR head in a separate worktree, then `python -I .agents/skills/eb-redteam-qa/scripts/probe_discover.py <checkout>`.
