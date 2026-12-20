### whsec-signing-key
- Goal: Make Polar webhook verification accept Standard Webhooks secrets and keep legacy raw secrets working. In `discover/billing.py`, add a private module-level helper `_signing_key(secret: str) -> bytes | None` that never raises:
  - `""` → `b""`, the existing missing-secret state.
  - A secret starting with `whsec_` → `base64.b64decode(secret[len("whsec_"):], validate=True)`. If decoding raises `binascii.Error` or `ValueError`, or the result is `b""`, return `None`, which means malformed.
  - Any other secret → `secret.encode()`, exactly today's behavior.

  In `Billing.__init__`:
  - Set `self._secret = _signing_key(webhook_secret)`.
  - When it is `None`, store `b""` and log one fixed record: `logging.getLogger(__name__).error("Polar webhook secret configuration error (invalid_whsec)")`. Pass no arguments, no `exc_info` and no part of the secret.
  - Keep the constructor signature, `from_env` (which already trims) and `__repr__` unchanged.

  Leave `_webhook_customer` exactly as it is. Its first check, `if not self._secret: return 503, None`, now covers both missing and malformed secrets, and the id, timestamp (±300 s), `v1,` signature, constant-time compare and JSON handling stay untouched. Production builds `Billing.from_env` once per process, so the log fires once per process and never per delivery.

  Update the `POLAR_WEBHOOK_SECRET` line in the module docstring to say:
  - It accepts a Standard Webhooks `whsec_<base64>` secret (the key is the decoded bytes after the prefix) or a legacy raw string (the key is the string itself).
  - A malformed `whsec_` value is treated as missing (503) and logged once.

  Add `import binascii` and `import logging` as needed. Never put real secrets in code or tests. Generate test keys with `os.urandom`/`secrets`.
- Files: `discover/billing.py`, `discover/test_billing_whsec.py`, `discover/test_paid_access_http.py`
- Depends: none
- Criteria: 1, 2, 3, 4, 6, 7, 8
- Tests:
  - `whsec_` secret from 24 random bytes. The delivery is signed with the decoded bytes over `f"{id}.{ts}.".encode() + body` and the header `webhook-signature: v1,<b64>` → 200.
  - Legacy raw secret `"legacy-raw"` signed with `b"legacy-raw"` → 200.
  - Malformed secrets `whsec_!!!notbase64`, `whsec_` and `whsec_====` each → 503 with no exception. `assertLogs("discover.billing", "ERROR")` captures exactly one record, equal to the fixed message, across construction plus two `webhook` calls.
  - With a `whsec_` secret configured, these are all 401:
    - a delivery signed with the full `"whsec_…"` string as the key
    - a delivery signed with an unrelated key
    - a missing `webhook-id`
    - a timestamp of now−301
    - a timestamp of now+301
    - a signature header with no matching `v1,` entry
  - For the valid and the malformed `whsec_` cases, captured log output and `repr(billing)` contain neither the secret string, its base64 part, the decoded key bytes nor their base64 form.
  - Owner-approved update to `discover/test_paid_access_http.py`: change only how the fixture secret and `signed()` build and sign with it (Polar style: `whsec_` + base64-encoded key, signing with the decoded key bytes after the prefix). Do not remove or weaken any assertion, and keep a legacy raw secret case without the `whsec_` prefix (covered by `test_legacy_raw_secret_still_accepted` in `discover/test_billing_whsec.py`).
  - The existing billing tests still pass unchanged.

### handoff-whsec-note
- Goal: Update the V1 app row in `docs/HANDOFF.md` for #328. Only the #328-related sentences change. Leave the rest of the row, the other pending items and the other rows as they are.
  - State that `POLAR_WEBHOOK_SECRET` accepts Standard Webhooks `whsec_<base64>` secrets (decoded bytes after the prefix are the key) and legacy raw secrets, and that a malformed `whsec_` value makes `/api/billing/webhook` answer 503 and logs a configuration error once.
  - Replace "For #298, after #328 merges, the Platform, SRE & Load Lead repeats one sandbox delivery on a deployment of the fixed revision." with this: before merge, one real sandbox delivery to a DEV deployment of the #328 PR branch head must be answered 200, with the result (status and event type only, no secrets or customer data) recorded in the PR.
  - In the "Still pending" sentence, keep #328 listed as pending its live check. Do not claim it passed.
  - Use role names only.
- Files: `docs/HANDOFF.md`
- Depends: none
- Criteria: 4, 5
- Tests: none (documentation only; checked by reviewing the diff). Criterion 5's actual delivery is the manual DEV check before merge, done in the delivery step and recorded in the PR body.
