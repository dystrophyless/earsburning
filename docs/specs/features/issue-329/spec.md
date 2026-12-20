## Goal

The Platform, SRE & Load Lead can't release current `main` to the standing DEV environment. The DEV build rejects every staged source path that contains a part starting with a dot. Current `main` (commit `9d8af84`) tracks one such file, `app/tools/openapi-gen/.gitignore`, so every DEV release of `main` stops before any image is built. DEV keeps serving an older PR head from before the paid-access merge.

When this is done, current `main` passes the DEV build's source check without weakening it, and a test makes sure it stays strict. The nested ignore rule (keep `node_modules/` of the API-type generator out of Git) moves to the repository's root ignore file, and the nested file is deleted. After the merge, the owner approves one standard DEV release of `main` as a separate step. Its `X-Preview-SHA` evidence is recorded on the Issue.

A dry run of the build's source check against `main` at `9d8af84` covered 302 tracked entries under `discover/`, `app/` and `design-system/`. Exactly one was rejected:

- `app/tools/openapi-gen/.gitignore` (mode `100644`, blob)

No other path in current `main` would block the build.

## Acceptance criteria

- [ ] 1. A DEV release of current main builds both images. Either the build skips tracked `.gitignore` files under the staged sources explicitly (and only those), or the file leaves `app/`. Other dotfiles are still rejected.
- [ ] 2. `python -B -m unittest infra.standing.test_deploy` covers the chosen rule.
- [ ] 3. The next trusted DEV release serves current main, shown by `X-Preview-SHA` on `/healthz`.
- [ ] 4. The repository no longer tracks `app/tools/openapi-gen/.gitignore`, and `git ls-files` lists no path under `discover/`, `app/` or `design-system/` with a part that starts with a dot.
- [ ] 5. After running the API-type generator's install step in `app/` (`npm run gen:api`), `git status` shows nothing new under `app/tools/openapi-gen/node_modules/`. The root ignore file now covers that folder.
- [ ] 6. The build's source check is unchanged: any staged path with a part that starts with a dot is still rejected with "Invalid source entry".
- [ ] 7. Negative case: a test feeds the build's source check a listing that contains a nested `.gitignore` under a staged folder (for example `app/tools/openapi-gen/.gitignore`). The build rejects it with "Invalid source entry" before writing any file and before any `docker build`.
- [ ] 8. Negative case: a test shows that other dotfiles under a staged folder (for example `app/.env` and `discover/.hidden/x.py`) are still rejected with "Invalid source entry".
- [ ] 9. Positive case: a test shows that a listing with only ordinary paths under `discover/`, `app/` and `design-system/` (no part starting with a dot) passes the source check and is staged.
- [ ] 10. A check that needs no AWS access runs the build's source check against the current `HEAD` listing and finds no rejected entry. The PR description records the dry-run result.
- [ ] 11. The existing tests in `infra.standing` still pass, and Ruff reports no new findings in the changed files.

## Out of scope

- Any change to AWS resources, images, task definitions or the DEV service within this PR, including running a DEV release.
- Loosening or rewriting the build's source rules, including an exception for `.gitignore` files.
- Other build blockers that aren't in current `main` (the dry run found none).
- The production deploy path, the pilot environment and any change to `EB_PAYMENTS` or other runtime switches.
- Fixes for #328 (webhook secret decoding) and #330 (free check failing on one unavailable source).
- Changes to the API-type generator itself, its pinned versions or its lockfile.

## Constraints

- The AWS guard applies: no AWS change without the owner's explicit approval of the exact change. Criterion 3 is evidence collected after the merge. Once the PR merges, the owner separately approves one standard DEV release of `main`. The Platform, SRE & Load Lead runs it from the trusted runner and records the `/healthz` `X-Preview-SHA` result on the Issue. The PR may use `Closes` when criteria 1, 2 and 4–11 pass. Criterion 1's "builds both images" is shown before the merge by the dry run plus the tests, and confirmed live by criterion 3.
- Keep the build's validation rule exactly as strict as it is now. Fix this only by keeping dotfiles out of the staged source tree.
- New tests go in new test files or new cases that the task owns, and existing tests stay as they are. Tests must not call `git` against the network, Docker or AWS. Stub the listing and the commands.
- Follow the repository workflow (`#329`: one branch, one PR, Issue number in every commit). Repository documents use role names only.
- Update the matching `docs/HANDOFF.md` row in the same PR so it no longer reports the DEV build as rejecting current `main`, and so it names the pending post-merge release evidence.
- Run with Python 3.11+ from the repository root. Run Ruff 0.14.14 on the changed Python files.

Track: standard
UI class: none
