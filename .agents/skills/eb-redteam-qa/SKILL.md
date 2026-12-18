---
name: eb-redteam-qa
description: Adversarially probe an earsburning PR head for IDOR, SQL injection, XSS, race conditions and rate-limit bypass, then validate the evidence report before it is posted.
---

# Red-team a PR

Use after normal QA passes, or when a PR touches auth, sessions, accounts, input handling or request limits. Judge only the PR head and report observed behavior. Never aim probes at production, a third-party host or a real account.

1. Fetch the PR head and note its full 40-character SHA. Check it out in a separate temporary worktree outside the repository.
2. Run `python -I .agents/skills/eb-redteam-qa/scripts/probe_discover.py <checkout>` and keep its JSON. It starts the Discover server from that checkout on 127.0.0.1 with a throwaway SQLite file and exercises:
   - IDOR: a second account, forged and missing sessions, an `account` parameter, a foreign `Host` header.
   - SQLi: payloads in the login, product, phrase and decision fields, then a check that the `users` table is intact.
   - XSS: a script payload stored and read back, JSON content type, `nosniff` and a Content-Security-Policy.
   - Race: parallel signups of one email and parallel wrong logins against the lock.
   - Rate limit: a locked account, email case and whitespace variants, `X-Forwarded-For` rotation, lock-out of a victim, and signup throttling.
3. Read the code the probes cannot reach (SSRF fetchers, `dangerouslySetInnerHTML`, string-built SQL) and add each as a probe with `"kind": "review"`. A probe the harness cannot run is `NOT_RUN`, never `PASS`.
4. Write the report JSON, then run `python .agents/skills/eb-redteam-qa/scripts/check.py report.json EXPECTED_SHA`. Shape:

   ```json
   {
     "pr": 240,
     "sha": "0123456789abcdef0123456789abcdef01234567",
     "probes": [{"class": "IDOR", "name": "anonymous request is refused", "verdict": "PASS", "evidence": "status 401"}],
     "findings": [{"id": "RT-1", "class": "race", "severity": "medium", "summary": "Lock check is not atomic"}],
     "commands": [{"command": "python -I scripts/probe_discover.py <checkout>", "exit_code": 0}]
   }
   ```

5. The helper only reads the report. It fails when the SHA differs, a class has no probe, a FAIL probe has no finding, a finding has no FAIL probe, a verdict or severity is unknown, or no command with an exit code is listed. Post the report as a PR comment only after a successful exit. A FAIL finding is a follow-up unless the PR introduced it. Mark which ones the PR introduced.
