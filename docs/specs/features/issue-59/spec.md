## Goal

A developer whose branch updates an existing test, such as the work for #54, cannot get `npm run verify` to pass, because a test-freeze rule left over from #340 reports the edit as a failure. Remove that rule, so that editing an existing test no longer makes the verification fail. All other verification stays as it is.

## Acceptance criteria

- [ ] The #340 test-freeze rule ("existing tests changed" and "existing-test differences", with its allowed-file list) is removed from design-system/verify_affect.py, and no code used only by that rule remains.
- [ ] A branch that edits an existing test file no longer gets a failure from that script for the edit.
- [ ] The remaining checks in the script are unchanged.

## Out of scope

- Any other check, test or threshold, in this script or elsewhere.
- Adding a replacement for the test-freeze rule, or changing the allowed-file list instead of removing the rule.
- Fixing other reasons `npm run verify` may fail.
- The changes belonging to #54 or other Issues.

## Constraints

- Only `design-system/verify_affect.py` and the matching row in `docs/HANDOFF.md` may change. The Issue's specification documents are process records and are not part of this limit.
- The rules against weakening or deleting existing tests during delivery still apply. This change removes only the script's automatic rule from #340.
- The script keeps running as part of `npm run verify` in the same way as before.

Track: fast
UI class: none
Owner pictures: no
