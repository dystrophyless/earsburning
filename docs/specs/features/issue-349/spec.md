# Specification for #349: production signup live check for email-first signup

## Goal

The operator who checks the signup limits on production (the Platform, SRE & Load Lead) follows a runbook that still uses one-step signup, which production rejects since #340. The updated runbook lets them prove both per-client limits with the email-first flow (5 signup starts and 5 created accounts per hour), receive test codes in a team catch-all mailbox without exposing them, and remove every account the check creates.

## Acceptance criteria

- [ ] The #302 live-check steps in `docs/infra/pilot.md` use the email-first endpoints (`start`, `verify`, `complete`) and describe how test codes are obtained without exposing them.
- [ ] Cleanup steps still remove every account the check creates.
- [ ] The runbook states that production runs with `resend_secret_arn` set and how to confirm it (`GET /api/auth/signup/status` returns `email-first`).
- [ ] `docs/HANDOFF.md` reflects the updated runbook.
- [ ] The runbook names the catch-all mailbox on `test.earsburning.app` as a prerequisite, with the number of the Issue that sets it up, and uses that domain for the six `rt2-<run>-<n>` addresses.
- [ ] Before any signup request, the operator confirms that the status check returns `email-first`, that mail to a random address at the test domain reaches the team mailbox and that the cleanup precheck reports no users. The runbook says to stop if any of these fails.
- [ ] From the first network, five signups succeed through `start`, `verify` and `complete` (the last returns `201`), and a sixth `start` returns `429`.
- [ ] The operator then runs `start` and `verify` for the sixth address from a second network with a different public address, returns to the first network and gets `429` from `complete`, which creates no account.
- [ ] The runbook keeps the check that a client-supplied `X-Forwarded-For` value does not bypass either limit.
- [ ] The runbook states the timing that affects the check: a code lasts 10 minutes with 5 attempts, the password step lasts 15 minutes, mail to one address is limited to once a minute and 5 an hour, and the sixth `complete` must run within an hour of the first account created.
- [ ] Codes, cookies and cleanup proofs do not appear in command history, terminal output that is kept, logs, Issues or PRs. The test mail is deleted from the mailbox after the run.
- [ ] Every `201` from `complete` is recorded for cleanup, including an unexpected sixth one. An uncertain response stops the run until it is reconciled.
- [ ] The check can be run against the already deployed release: no step of it requires a #302 release or migration to be pending.
- [ ] No step of the check sends the one-step `POST /api/auth/signup` request.
- [ ] The documented request sequence, run against a local email-first server with two simulated client addresses, returns the statuses the runbook states.

## Out of scope

- Changing signup behaviour or limits.
- Changing application code, including the cleanup tool.
- Creating the mailbox, DNS records or provider setup: this belongs to a separate prerequisite Issue.
- Running the live check on production, which needs separate owner approval.
- Making `privacy@earsburning.app` or any other address at the apex domain receive mail.

## Constraints

- The mailbox setup is a separate Issue (#356), owned by the Platform, SRE & Load Lead, created before this runbook is written so that it can be named by number. It changes `infra/`, needs an administrator apply and needs a delivery test, none of which a documentation change can verify. Including it here would move this Issue to `Track: standard`.
- This Issue can merge before the mailbox exists. The live check cannot run until it does.
- The prerequisite adds records on `test.earsburning.app` only. Existing sending records (`send`, `rsend`, `resend._domainkey`, `_dmarc`) and the website records stay unchanged.
- The mailbox is created for this purpose, is not anyone's personal address and is not written into the repository.
- Codes are read from the team mailbox only, never from the database or the mail sender's dashboard.
- The runbook uses role names, not member account names.

Track: fast
UI class: none
