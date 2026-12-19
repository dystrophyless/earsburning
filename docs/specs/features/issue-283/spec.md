## Goal

The founders who use the earsburning app depend on its frontend and the Discover API agreeing on request and response shapes. Today the frontend's API types are written by hand in the app. Nothing stops them from drifting away from the published OpenAPI contract, and nothing checks the main browser journey automatically. Contributors from parallel tracks open pull requests every day, and they have no automatic signal when they break either one.

When this is done:
- The app's API layer takes its TypeScript types from a file generated with `openapi-typescript` from `docs/specs/openapi.yaml`. That file is committed.
- A type stays hand-written only where the specification and the app's real usage disagree. Each one carries a comment, and the full list of disagreements is recorded as follow-up work.
- Every pull request runs a schema-drift check and the headless Playwright journey in `app/e2e.py`. Either one fails the PR check when it finds a problem, and E2E failures leave screenshots to inspect.

## Acceptance criteria

- [ ] The app has a single documented command that regenerates the TypeScript API types from `docs/specs/openapi.yaml` using a version-pinned `openapi-typescript`. Running it twice in a row on an unchanged specification produces byte-identical output.
- [ ] The generated types file is committed, is marked as generated and not for manual edits, and matches the output of the regeneration command on the committed specification.
- [ ] The app's API layer uses the generated types for every request and response shape where the specification matches the app's current usage.
- [ ] Each API type that still differs from the generated one stays hand-written, with a comment next to it that names the mismatch and the related OpenAPI path or schema.
- [ ] The implementation report lists every remaining specification/app mismatch in one place as remaining work for a separate Issue.
- [ ] The existing fetch wrapper, session-loss notification (`onSessionLost`) and error handling behave as before: the same requests, the same 401 handling, the same error messages.
- [ ] `npx tsc --noEmit` and `npm run build` in `app/` pass with the generated types in use.
- [ ] The `node --test` app tests that already exist still pass. No existing test is changed.
- [ ] `app/e2e.py` passes locally against the build that uses the generated types, with every existing step still present.
- [ ] Every pull request runs a schema-drift step in `.github/workflows/agent-checks.yml` that regenerates the types and fails when the committed generated file differs (`git diff --exit-code`).
- [ ] Negative case: a change to `docs/specs/openapi.yaml` that affects generated types, committed without regenerating, makes the drift step fail. A message tells the contributor which command to run.
- [ ] Negative case: hand-editing the generated file without changing the specification makes the drift step fail.
- [ ] Every pull request runs a separate `e2e` job in the same workflow. It builds the app, installs a version-pinned Playwright for Python with Chromium, and runs `app/e2e.py` headless.
- [ ] Negative case: when `app/e2e.py` exits non-zero, the `e2e` job fails and the PR check is red. The job is not `continue-on-error`.
- [ ] When the `e2e` job fails, it uploads as a workflow artifact the `EB_SHOTS` step screenshots and `earsburning-e2e-failure.png`, whichever exist. A passing run does not depend on the upload.
- [ ] All new actions are pinned to a full commit SHA with a version comment, like the existing steps. The new job keeps `contents: read`, `persist-credentials: false` and a `timeout-minutes` limit.
- [ ] Existing jobs and steps in `agent-checks.yml` stay unchanged in behavior. The existing OpenAPI route-parity check (`docs/specs/check_openapi.py`) still passes.
- [ ] The PR gives the owner an exact checklist for adding the drift and E2E checks to the required status checks on `main`: the check names exactly as GitHub shows them, and where to click. It does not claim this setting has been applied.
- [ ] Verification in the PR description cites only commands and CI runs that actually took place, with their real results.

## Out of scope

- Changing `docs/specs/openapi.yaml`, or fixing specification/app mismatches in the specification or the server. These are listed as follow-up work.
- A typed runtime client (`openapi-fetch` or similar), or rewriting the request, session or error logic.
- New E2E scenarios, or changes to the user journey in `app/e2e.py` beyond what CI needs to run it.
- Changing the logic of `docs/specs/check_openapi.py` unless strictly required.
- Applying branch protection or required-check settings on GitHub.
- Editing `docs/HANDOFF.md` (Track F syncs it later), the server code, the design system, or other workflows.
- Visual regression testing, cross-browser runs and load testing.

## Constraints

- File boundaries (strict): `app/**`, `docs/specs/check_openapi.py` and `.github/workflows/agent-checks.yml` only.
- Generator and Playwright versions are pinned exactly. Installs stay reproducible (`npm ci` with the committed lockfile).
- CI uses Node 22 and Python 3.12, like the existing jobs. The E2E run stays offline: the fake mailer, fixed sources and stubbed model already in `app/e2e.py`, with no secrets and no external network calls from the app under test.
- Any new app dependency must not grow the production bundle at runtime. Generated types are compile-time only.
- No fabricated results. Test outcomes, CI runs and screenshots are reported only when real.
- Repository text uses role names only, and the product name is lowercase "earsburning".
