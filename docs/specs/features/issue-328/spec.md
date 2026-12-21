## Goal
The operator of earsburning has to be able to turn on paid access (`EB_PAYMENTS=1`) in production. Polar now issues webhook endpoint secrets in the Standard Webhooks format `whsec_<base64>` and signs each delivery with the base64-decoded bytes after the prefix. Webhook verification uses the whole configured string as the signing key. Because of that, every real Polar sandbox delivery to DEV was rejected with 401, and in production a paying customer's access could stay unchanged until the return route or a later read. When this is done, deliveries signed with a `whsec_` secret are accepted. Secrets in the older raw format still work. A malformed secret is reported as a configuration problem instead of rejecting every delivery as unauthorized.

## Acceptance criteria
- [ ] A secret starting with `whsec_` is base64-decoded after the prefix and the decoded bytes are the HMAC key. Any other secret keeps the current raw-string behavior.
- [ ] A malformed `whsec_` secret (not base64, or empty after decoding) makes the webhook route answer 503 like a missing secret, without a traceback, and logs a sanitized configuration error once.
- [ ] Unit tests sign a delivery with a `whsec_` secret the way Standard Webhooks does and get 200, cover the legacy secret, and cover the malformed case.
- [ ] The `POLAR_WEBHOOK_SECRET` note in `discover/billing.py` and the HANDOFF V1 app row mention the accepted formats.
- [ ] With a `whsec_` secret configured, a delivery signed with the raw `whsec_…` string as the key (or with any other wrong key) is answered 401.
- [ ] With a `whsec_` secret configured, the existing checks still reject a delivery that has a missing `webhook-id`, a timestamp more than 300 seconds old or in the future, or no matching `v1,` signature (401).
- [ ] Neither the configuration error log, the HTTP response nor any other output contains the secret, any part of it, or the decoded key.

## Out of scope
- The live check with a real Polar sandbox delivery answered 200. It moved to #314, which must pass before paid access (`EB_PAYMENTS=1`) is turned on in production. The normal DEV release cannot enable payments on DEV, and the same decode was already accepted on 28 real sandbox deliveries during #314.
- Rotating, creating or changing Polar webhook endpoints or their secrets in Polar.
- Turning on `EB_PAYMENTS=1` in production, or any production deployment or promotion.
- Changes to event handling after the signature is accepted: event types, account lookup, access changes, the return route or reconcile reads.
- Supporting more than one configured secret at the same time (rotation overlap) or any signature scheme other than Standard Webhooks `v1` HMAC-SHA256.
- Changing how a missing secret is handled, apart from treating a malformed `whsec_` secret the same way.

## Constraints
- Security: compare signatures in constant time, as today. Do not loosen the timestamp tolerance or the header checks. Do not echo the secret or the decoded key in logs, errors, test output or the PR. Only a fixed, sanitized error message may be logged.
- Compatibility: a configured secret without the `whsec_` prefix keeps its current behavior exactly. Its signatures, statuses and the missing-secret 503 stay the same. Surrounding whitespace in the environment variable is still trimmed, as today.
- The malformed-secret error is logged once per process at configuration or first use, not once per delivery.
- The tests use only synthetic secrets generated for the test. No real Polar secret goes into the repository, the PR or the test fixtures.
- No live Polar delivery is needed to merge #328. The live check is tracked in #314.
- Follow the repository rule of 1 Issue → 1 Branch → 1 PR. The PR body uses `Closes #328`.
- This touches billing, so Fast Track is not allowed even though the change is small.

Track: standard
UI class: none
