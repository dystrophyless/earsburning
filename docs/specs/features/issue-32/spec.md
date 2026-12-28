## Goal

Maintainers need the repository's secret scan to pass on public history. Four verified test false positives are still reported because the recorded commit identifiers in the ignore list do not match them. After the change, only those four identifiers are refreshed, the scan reports no findings, and it still detects unrelated secret-like content.

## Acceptance criteria

- [ ] In an isolated clone built only from public refs, the unchanged redacted all-ref Gitleaks scan with the current ignore list reports exactly four findings.
- [ ] Each of the four baseline findings matches exactly one existing ignore entry by path, rule and line, and is confirmed to be a test false positive.
- [ ] Each of the four updated entries contains the full commit identifier that the baseline scan reports for its matching finding.
- [ ] The updated `.gitleaksignore` is byte-identical to the original except for those four commit identifier fields, so paths, rules, lines, comments, entry order, line endings and ignore scope are unchanged.
- [ ] In an isolated clone built from public refs, the same scan with the updated ignore list reports zero findings and exits successfully.
- [ ] In a disposable copy using the updated ignore list, the same scan detects an unrelated synthetic finding and exits unsuccessfully.
- [ ] The synthetic value is not a real credential and does not appear in the repository, any pushed ref or any published evidence.
- [ ] Scan output used as evidence is fully redacted and contains no matched values.
- [ ] The only changed files are `.gitleaksignore` and two documentation exceptions: the required row in `docs/HANDOFF.md` and this Issue's `spec.md`.

## Out of scope

- Adding, removing, reordering or broadening ignore entries.
- Rewording or reformatting comments.
- Changes to tests, CI workflows, scanner configuration, scanner version or the scan command.
- Changes to the files that contain the test false positives.
- Rewriting repository history or changing existing refs to alter scan results.

## Constraints

- Use Gitleaks 8.24.3, the version pinned by CI, and the same scan command as the existing CI check, including full redaction and scanning of all refs.
- If the baseline does not report exactly four findings, or any finding does not match an existing entry by path, rule and line, stop and report the mismatch without adding exceptions.
- Do not bypass, disable or weaken any required check.
- Keep the positive control local and disposable.
- Public text must contain no matched or synthetic values, private paths, private context or account names.

Track: fast
UI class: none
Owner pictures: no
