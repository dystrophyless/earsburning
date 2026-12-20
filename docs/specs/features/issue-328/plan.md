UI: none

## Approach
Turn the configured secret into the signing key once, when `Billing` is built, and keep the verifier unchanged after that.

- `Billing.__init__` takes `webhook_secret` (already trimmed by `from_env`) and calls a new module-level helper, `_signing_key(secret: str) -> bytes | None`:
  - `""` → `b""`. This is the existing "missing secret" state, so the route still answers 503.
  - Starts with `whsec_` → `base64.b64decode(secret[6:], validate=True)`. `validate=True` rejects characters outside the standard base64 alphabet instead of silently dropping them. If decoding raises `binascii.Error`/`ValueError`, or the result is `b""`, return `None`, which means malformed.
  - Anything else → `secret.encode()`. This is today's raw-string behaviour, byte for byte.
- `self._secret` holds the key bytes. A malformed secret is stored as `b""` plus a flag `self._secret_invalid = True`. `_webhook_customer` keeps `if not self._secret: return 503, None` as its first line, so missing and malformed secrets take the same path. No traceback is possible because nothing is decoded per request.
- Logging: when `_signing_key` returns `None`, `__init__` logs one fixed message, `logging.getLogger(__name__).error("Polar webhook secret configuration error (invalid_whsec)")`. It has no arguments, no `exc_info` and no part of the secret. This matches the existing fixed-message style (`Fit check configuration error (invalid_route_config)` in `discover/__main__.py`). Production builds `Billing.from_env` once per process (`discover/__main__.py:963`), so this logs once per process and never once per delivery.
- The HMAC, timestamp window, `webhook-id` check, `v1,` signature parsing and constant-time compare in `_webhook_customer` stay unchanged. Only the key fed to `hmac.digest` changes.
- Update the module docstring line for `POLAR_WEBHOOK_SECRET` to: Standard Webhooks `whsec_<base64>` (key = decoded bytes after the prefix) or a legacy raw string (key = the string itself); a malformed `whsec_` value is treated as missing (503) and logged once.

## Files to change
- `discover/billing.py`: add `_signing_key`, change `Billing.__init__`, add the one-time log and update the docstring note (criteria 1, 2, 4, 6–8).
- `discover/test_billing_whsec.py` (new): unit tests (criteria 1–3, 6–8).
- `docs/HANDOFF.md`, V1 app row: say that `POLAR_WEBHOOK_SECRET` accepts `whsec_<base64>` and legacy raw secrets, and that a malformed `whsec_` value answers 503. Replace "after #328 merges, the Platform, SRE & Load Lead repeats one sandbox delivery on a deployment of the fixed revision" with the pre-merge DEV check result recorded in the PR (criteria 4, 5). Leave the other pending items unchanged.

## Shared interfaces
- `discover.billing._signing_key(secret: str) -> bytes | None` is private and never raises. `None` means a malformed `whsec_` secret.
- `Billing(..., webhook_secret: str = "")`: the signature is unchanged. Public behaviour of `Billing.webhook(headers, raw, *, customer_reference=False)` is unchanged except for the key derivation. Return values stay the same: 503 missing or malformed secret, 401 bad id, timestamp or signature, 400 bad JSON, 200 accepted.
- No route, OpenAPI, database or environment-variable name changes.

## Risks and edge cases
- **Lenient decoding:** without `validate=True`, `b64decode` would drop invalid characters and could turn a corrupted secret into a wrong key, giving silent 401s. Strict decoding prevents that. Padding errors count as malformed.
- **`whsec_` alone, or `whsec_` + `"===="`:** both decode to empty → malformed → 503.
- **A legacy raw secret that happens to start with `whsec_`:** it is now decoded. Polar's own scheme says the same, and the spec accepts it.
- **Whitespace:** `from_env` already trims it. Inner whitespace makes `validate=True` fail → malformed. This is intended.
- **Leak paths:** the log message is constant. Tests must assert that neither the secret nor the decoded key appears in the captured log output or in the return values.
- **Live check (criterion 5):** the DEV build may still fail on the tracked `app/tools/openapi-gen/.gitignore` (#329). If #329 is not fixed on the branch base, the Platform, SRE & Load Lead needs the same workaround used for #314. That is a deployment step, not a code change in this Issue.

## Verification per criterion
1. Test: build a random 24-byte key `k` and set `secret = "whsec_" + b64encode(k)`. Sign `f"{id}.{ts}.{body}"` with HMAC-SHA256 using `k`, the way Standard Webhooks does, and send `webhook-signature: v1,<b64>` → 200. Test: a raw secret `"legacy-raw"`, signed with `b"legacy-raw"` → 200.
2. Tests: `whsec_!!!notbase64`, `whsec_` and `whsec_====` each return 503 with no exception. `assertLogs("discover.billing", "ERROR")` captures exactly one record across construction plus two `webhook` calls, and the message equals the fixed string.
3. Covered by the tests for 1, 2, 6 and 7 in `discover/test_billing_whsec.py`.
4. Review of the docstring and the HANDOFF row in the diff.
5. Manual check before merge: deploy the PR head to DEV with the real sandbox `whsec_` secret, trigger one sandbox delivery, and record its status 200 and event type in the PR body. No secret or customer data goes in the PR.
6. Test: with a `whsec_` secret configured, a delivery signed with the whole `"whsec_…"` string as the key → 401. A delivery signed with an unrelated key → 401.
7. Tests with a `whsec_` secret: missing `webhook-id` → 401; timestamp now−301 → 401; timestamp now+301 → 401; signature header without a matching `v1,` entry → 401.
8. Test: for the malformed and the valid `whsec_` cases, assert that neither the secret string, its base64 part nor the decoded key bytes (or their base64 form) appear in any captured log record or in `repr(billing)`.

Run `python -B -m unittest discover -s discover -t .` (or the project's usual discover-suite command) so the existing billing tests still pass unchanged.

No ADR needed: this is a local key-derivation fix that follows Polar's documented Standard Webhooks scheme, with no new dependency, interface or architectural choice.
