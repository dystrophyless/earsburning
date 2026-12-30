# Verification, delivery and escalation

This module holds the detailed merge rule, sequential QA-then-Final-Review
verification flow, `gate delta` rules, PR metrics template, release reporting,
settings rules, escalation (`When the team is stuck`) and research rules
referenced from [PROCESS.md](PROCESS.md#merge-rule).

## Merge rule

This applies to every change, including Track `S`, documentation and "do it
yourself" work.

1. Bring `origin/main` into the branch with
   `git merge origin/main -m "Merge main into issue-N for #N"` (the Issue check
   needs the number). Update the matching row in [HANDOFF.md](../HANDOFF.md)
   and commit it. No commits follow this step unless the checks below restart.
2. Run `python -B -m orchestrator gate precheck --issue N` locally (checks ruff,
   tests, `roles`, `gitleaks` over `origin/main..HEAD`, optional
   `xenon`/`vulture`, AST test-quality guard, and planning consistency). Fix
   any failure before pushing or launching expensive roles.
3. Run the publication check, push the branch, open (or update) a **Draft PR**
   (`gh pr create --draft`), and run `gh pr checks <pr> --watch --fail-fast`.
   GitHub CI must be green (`0`) before launching QA or Final Review.
4. On that green head SHA, run **sequential verification** (respecting the
   project-wide concurrency caps in
   [PARALLEL.md](PARALLEL.md#quota-concurrency-caps-and-session-hygiene)):
   - **Round 1 (`QA -> Final Review`):** Launch fresh **QA** (`qa`) first on
     the green Draft PR CI head SHA. Launch fresh **Final Review**
     (`consistency_review`) **only after QA passes** on that SHA. If QA fails
     before Final Review has ever passed, there is no passed SHA for
     `gate delta` yet: return findings to Dev, commit the fix, re-run
     `precheck` and Draft PR CI, re-run fresh QA until it passes, and then
     launch fresh Final Review once QA passes.
   - **Round 2+ (blocking role first under `gate delta`):** Once an initial
     passing verdict exists for the non-blocking role (and both roles must
     produce an initial passing verdict before any delta-based reuse applies),
     classify the diff from the last passed SHA with
     `python -B -m orchestrator gate delta <passed_sha> HEAD`:
     - **`D0` (Mechanical):** only `docs/HANDOFF.md` or AST-identical Python
       formatting (never CI/workflow/tests/rules/prod behavior) → green
       `precheck` + green CI suffices.
     - **`D1` (Delta):** bounded non-sensitive fix (`<=3` prod files, `<=150`
       prod lines) or test-only change with byte-identical prod code → run the
       blocking role first; after it passes, run a targeted delta check of the
       other role only if its scope changed (or one independent
       test-equivalence check for test-only changes).
     - **`D2` (Full):** everything else (sensitive paths, deleted tests, `>3`
       prod files, `>150` prod lines, contract/state changes, merge conflicts)
       → run the blocking role first; after it passes, run a full fresh pass of
       the other role on that SHA.
5. Run `python -B -m orchestrator gate audit-run --issue N` from the Issue
   worktree. The latest QA and Final Review runs must each report a single
   passing verdict and the full SHA they checked. An earlier pass cannot
   replace a missing or failed result. Update the PR body with the QA result,
   Final Review result, commands run, any fallback used and the
   [PR metrics line](#pr-metrics). Mark the PR ready (`gh pr ready <pr>`),
   verify `gh pr checks <pr> --watch --fail-fast` exits `0`, and run
   `gh pr merge <pr> --merge --match-head-commit <sha> --subject "Merge PR #<pr> for #N"`.
6. Check `https://earsburning.app/release.json` and report completion using the
   [reporting rule](#reporting-rule).

**Invariants:**

- A new commit restarts checks under the `gate delta` classification above;
  never carry an old `PASS` onto an unclassified commit.
- If `main` moves afterwards, merge as is only when GitHub reports no conflict
  and the new commits touch neither the PR's files nor shared contracts,
  schemas or dependencies. Otherwise merge `origin/main` and re-verify.
- Never use `--admin`. Never edit branch protection, a workflow, a check or a
  test to get a change through.
- Agents never deploy by hand. A bad change is undone by a revert through a new
  Issue.
- After an uncertain merge result, read the PR state before any retry.
- A criterion the plan names as provable only after merge is reported as
  `pending live`, not `pass`; it does not block the merge, and the PR says
  `Refs #N` until the proof is recorded.

## PR metrics

Include one concise `Metrics:` line in every PR body before marking the PR
ready so workflow thresholds (`D1`/`D2` cutoffs, Dev profile routing and defect
sources) can be reviewed after 10–15 Issues without extra tooling:

```text
Metrics: rounds=QA:<n>/FR:<n>, dev=<dev|dev_critical|mixed|diy>, deltas=<D0/D1/D2|none>, defects=<contract|plan|code|ci|none>
```

- `rounds`: number of QA and Final Review (`FR`) rounds run on this PR.
- `dev`: primary author profile (`dev`, `dev_critical`, `mixed` or `diy`).
- `deltas`: comma-separated `gate delta` classifications on round 2+ (or `none`
  if merged on round 1).
- `defects`: comma-separated root-cause categories caught after Dev
  (`contract`, `plan`, `code`, `ci`, or `none`).

## Reporting rule

After merging a change, check `https://earsburning.app/release.json` for up to
30 minutes.

- Say "on the site" only if
  `git merge-base --is-ancestor <merge commit> <live>` succeeds and the state
  is not `broken`.
- If the address does not exist yet, before first setup, say "ready, not yet
  live".
- If the change does not appear, or the state is `failed` or `broken`, say so,
  check the image build and fix it with a new Issue.
- If a site that was set up cannot be reached, tell the owner it needs
  attention.

## Settings

- Put a new or changed setting in `compose.yaml` or code, not in
  `*.env.example`.
- Plan a new secret as a one-time owner action before merge, and update its
  `*.env.example` template and pinned test together.
- Changes under `infra/server/aws` are not released automatically.

## When the team is stuck

This covers a second plan or design `BLOCK`, a third QA or final-review
failure, a check that stays red, and a component that cannot be built.

1. Make one more attempt with a fresh author thread on the role's next fallback
   model, given the findings.
2. If that fails, ask the owner once, in product language: what was tried, two
   or three options with cost and effect (including releasing the part that
   works), and one recommendation. Never ask who is right in a review.
3. Continue all work that does not depend on the answer.

A partial release runs QA, review and checks on the narrowed scope and uses
`Refs #N`. It never merges a failed result.

## Research

This applies to research that runs experiments, spends money or needs more than
one reply. It launches no Dev.

1. Before the first experiment, record the done criterion, money estimate and
   time cap, in the Issue if there is one, otherwise in the first reply. Free
   research has an estimate of zero. Spending follows the
   [paid work rule](PAID_SERVICES.md).
2. Study existing practice first. Report what was found and why it is or is
   not enough.
3. A fresh `consistency_review` thread checks the direction once, and again
   only if the direction changes. It does not check each experiment. The owner
   reviews neither.
4. Stop when the done criterion or time cap is reached, with exactly one
   recommendation. Never ask "continue?" and never extend the time cap. Money
   never ends research by itself.
