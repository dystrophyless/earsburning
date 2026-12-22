# ADR 0022. Verify signup email before creating an account

Status: Proposed. Issue #340.

## Context

The existing verified-signup flow creates an account and signup session before email verification. The owner approved email first, then a code, then password choice. Abandonment must create no account, and a verified browser can resume for 15 minutes. Existing unverified accounts must finish with their existing passwords. The server also supports `--auth` without a verifier. [ADR 0018](0018-shared-signup-limit-in-production.md) governs completed signup admission and signup-session proofs.

## Decision

Keep pending signup in a short-lived database enrollment tied to a dedicated browser cookie, a non-secret enrollment ID and an email address. The browser sends the ID displayed by the form in `X-Signup-Enrollment-Id` when verifying, resending, completing or cancelling. Validate that ID against the cookie-bound enrollment in the same transaction as the state change. An outdated view cannot complete or cancel a different enrollment. Completion consumes the verified enrollment in the transaction that creates the account and normal session.

Expose the configured signup mode through `GET /api/auth/signup/status`. Use email-first signup with verification enabled. Preserve Email and Password signup and immediate account creation in the existing mode without a verifier. Keep the account-backed verification flow for legacy unverified accounts.

Use separate shared limits for signup starts, sends to an email address and completed signups. Reserve send allowance before contacting the configured mail provider. Existing verified addresses receive private sign-in guidance and the same public signup state as new addresses. Use an additive migration and retain ADR 0018’s trusted client identity, atomic completion quota and cleanup proof.

## Alternatives

- Create a user row at email entry and add the password later. Abandonment would leave an account row and change ownership and cleanup rules.
- Use only a browser cookie to choose the enrollment. A form opened before an address change would have no way to identify the address it displayed.
- Infer signup mode from an endpoint failure. A transport error would be indistinguishable from a server configured for direct signup.
- Spend a completed-signup slot at email entry. Unfinished signups would consume the allowance for account creation.

## Consequences

The database stores short-lived signup and admission records alongside existing account data. Account creation, sign-in and attribution have one commit point. A stale form requires the browser to reload the active signup state before submitting again. Migration and API rollout preserve legacy account records and the previous schema readers, while the new API requires coordinated app and server rollout. Tests cover both server modes, stale-tab completion and cancellation, expiry, mail ambiguity, concurrency, legacy completion and both database backends.
