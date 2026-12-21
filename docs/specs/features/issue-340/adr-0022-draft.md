# ADR 0022. Verify signup email before creating an account

Status: Proposed. Issue #340.

## Context

The existing flow creates an account and signup session before email verification. The owner approved email first, followed by a code and then password choice. An abandoned signup must create no account. A verified browser can resume for 15 minutes. Existing unverified accounts must finish with their existing passwords. ADR 0018 already governs completed signup admission and signup-session proofs.

## Decision

Keep pending signup in a short-lived database enrollment tied to a dedicated browser cookie and an email address. The enrollment can receive and verify a code and submit one password. The normal session and account are created only when the verified enrollment is consumed in the account-creation transaction.

Use separate shared limits for signup starts, sends to an email address and completed signups. Hold the applicable counters and challenge transitions to the same concurrency guarantees as account creation. Reserve send allowance before contacting the existing mail provider. For an existing verified address, show the same public signup state and email sign-in guidance privately.

Add the enrollment schema through an additive migration. Keep the existing account-backed verification flow for legacy unverified accounts. Extend the API and generated client types for start, status, verification, resend, completion and cancellation. Reject password-first account creation in verification-enabled deployments. Preserve ADR 0018’s trusted client identity, atomic completion quota, and cleanup proof.

## Alternatives

- Create a user row at email entry and fill in the password later. Abandonment would leave an account row and change ownership and cleanup rules.
- Carry all signup state in a browser token. One-use completion, revocation, attempt counts and admission across instances would still require shared state.
- Spend a completed-signup slot on email entry. Unfinished signups would consume the allowance reserved for account creation.

## Consequences

The database stores short-lived signup and admission records alongside existing account data. Account creation, sign-in and attribution have one commit point. Rolling deployment can keep legacy user records and the previous schema readers intact, while the new API requires coordinated app and server rollout. Tests must exercise expiry, mail ambiguity, concurrency, legacy completion and migration on both database backends.
