UI: none

## Approach

Add an explicit pre-approval component-only mode to `orchestrator/gates.py`, `orchestrator/dispatch.py`, and `orchestrator/hooks.py`. Reuse `dev` and `dev-critical` and their current model selection, raw-launch blocking, commit and push guards, and test-quality checks.

```sh
python -B -m orchestrator dispatch dev --issue N --component-only --component-kind <affect|custom> --component <slug> --task <slug> --files <paths>
python -B -m orchestrator gate verify-wave --issue N --component-only --tasks <slug>
python -B -m orchestrator dispatch record --issue N --thread <tid> --verdict DONE
```

- Accept component mode only for the two Dev roles. Require kind, component slug, task slug, and a nonempty explicit file list. Accept repeated `--files` and comma-separated entries, preserving empty entries for validation. Reject component arguments on normal dispatch.
- Require exactly one `Track: full` and one `UI class: required` in the target specification, with no `plan.md` or `tasks.md`. Allow absent `ui-spec.md` or a regular, readable UTF-8 draft with no standalone `Status: Approved` line. Reject approved, unreadable, non-regular, or symlinked UI specs. Include the draft in the prompt when present.
- Preserve the full planning and plan-review requirement after any component reservation or run is recorded. Reject Fast Track reclassification in `task_scope`, `_check_plan_pass`, and `check_pre_spawn`. Treat unreadable or malformed gate state as a failure. Preserve normal Fast Track, Standard Track, post-approval Dev, and delivery gates.
- The prompt identifies the component, dispatch revision, exact allowed paths, applicable draft, and Dev verification commands. The orchestrator commits the verified component on the same Issue branch before resuming design. Component runs count as Dev authors for QA and final-review model separation.

## File scope

Derive `<Pascal>` by capitalizing each hyphen-separated component slug segment. Component slugs match `^[a-z0-9]+(?:-[a-z0-9]+)*$` and task slugs match `^[a-z0-9][a-z0-9_-]*$`. Preserve the denied tokens on the slug and dedicated basenames: `auth`, `billing`, `schema`, `contract`, `login`, `signup`, `password`, `payment`, `checkout`, `subscription`, `session`, `token`, `secret`, `admin`, `account`, `settings`, `onboarding`, `feed`, `signals`, `page`, `screen`, `view`, `shell`, `layout`, `route`, `router`, `store`, `api`, `fetch`, and `state`. The existing `state` exception for exact affect slug `empty-state` lets it reach the pinned-item check, which rejects it on the current baseline.

Resolve the baseline, normally `origin/main`, and dispatch `HEAD` to commit IDs. Require every declared dedicated asset to be absent at both commits, including case-equivalent names. Check affect item membership in `PINNED` at both commits. Recheck frozen inputs before spawn and when binding the returned thread. Validate later operations against the recorded commits, including after the component lands. Fail closed on unresolved revisions or unreadable Git data.

Classify reserved shared paths before applying slug-derived rules. In particular, `affect-theme.css`, `affect-theme.test.mjs`, and `affect-registry.css` are affect-only, regardless of slug. Only paths in the tables are eligible. Preserve exclusions for shared tokens, base and page styles, unrelated tests, build and verifier infrastructure, application and Designer files, planning artifacts, and sensitive paths.

Require exact repository-relative POSIX declarations. Reject empty entries, case-folded duplicates, absolute or drive paths, backslashes, embedded commas, wildcards, control characters, whitespace padding, empty, dot, dotfile or parent segments, trailing dots or spaces, Windows device names, short-name aliases, symlink segments, and resolved escapes. Use normalized, case-folded paths for conflict checks.

### AffectUI Classic port

Paths are relative to `design-system/`. Required paths must be declared and changed in the verified wave.

| Path | Scope | Required result or restriction |
| --- | --- | --- |
| `scripts/affect-registry.mjs` | Required shared | Add exactly one `"<slug>"` to `PINNED`. Preserve other entries and code. |
| `affect/source/<slug>.json`, `src/ui/affect/<slug>.tsx` | Required dedicated | New source and transformed component for the exact item. Verify both with `affect:check`. |
| `affect/registry.lock.json` | Required shared | Compare parsed JSON with dispatch `HEAD`. Require identical top-level keys and values outside `items`. Require the selected name to be absent at `HEAD` and appear exactly once in the result. Removing that entry from the result must leave the same ordered array of complete existing entry objects. Reject duplicate object keys, duplicate item names, malformed input, and additions, deletions, or changes to existing provenance, hashes, or metadata. Verify the added item with `affect:check`. |
| `src/styles/affect-registry.css` | Required shared | Generated stylesheet for the expanded registry. Verify it with `affect:check`. |
| `affect/README.md` | Required shared | Add a provenance row for `<slug>`. Additional patch rows must refer to the documented component selector prefix. Preserve existing lines. |
| `src/catalog/Catalog.tsx` | Required shared | Add exactly one balanced `RegistrySpecimen` with `name="<slug>"` inside the existing `function Components`, before its `<Specimen title="Hand-built">`. Render the selected item. Allow at most one item import from `../ui/affect/<slug>` or its declared wrapper from `../ui`. Preserve existing lines. |
| `verify_affect.py` | Required shared | Add exactly one literal `REGISTRY["<slug>"]` entry with a selector matching `^\.(?:ui\|eb)-[a-z0-9][a-z0-9_-]*$`. Preserve every original pair and all AST statements outside the assignment. |
| `src/ui/<Pascal>.tsx`, `src/ui/index.ts` | Optional dedicated wrapper and shared barrel | Barrel additions export only from `./<Pascal>` and require the wrapper. |
| `src/styles/<slug>.css`, `src/styles/index.css` | Optional dedicated CSS and shared index | The index addition must be `@import "./<slug>.css";` and requires the dedicated CSS. |
| `src/styles/affect-theme.css`, `tests/affect-theme.test.mjs` | Optional shared | Added rules target only the component prefix or documented patches. Theme test changes add assertions only and require a theme patch. Preserve existing lines. |
| `tests/<slug>.test.mjs` | Optional dedicated | New test for the exact component. |

### Custom component

| Path | Scope | Required result or restriction |
| --- | --- | --- |
| `src/ui/<Pascal>.tsx` | Required dedicated | Implement and export the named component using project tokens. |
| `src/catalog/Catalog.tsx` | Required shared | Add exactly one balanced `Specimen` inside the existing `function Components`, before its `<Specimen title="Hand-built">`. Import the named component from `../ui/<Pascal>` or from `../ui` when the declared barrel addition exports it. Render that component and demonstrate applicable states. Preserve existing lines, `RegistrySpecimen` entries, and `handBuilt`. |
| `src/ui/index.ts` | Optional shared | Add exports only from `./<Pascal>`. Preserve existing lines. |
| `src/styles/<slug>.css`, `src/styles/index.css` | Optional dedicated CSS and shared index | The index addition must be `@import "./<slug>.css";` and requires the dedicated CSS. |
| `tests/<slug>.test.mjs` | Optional dedicated | New test for the exact component. |

For both kinds, validate shared diffs against dispatch `HEAD`. Ground the catalog check in `function Components({ theme, onTheme } …)`, rendered as `<Components … />` by the catalog route. Check that the insertion is inside its returned JSX and before its existing Hand-built specimen. A similarly named function or an anchor elsewhere in the file does not qualify. Reject unrelated imports, extra specimens, scripts, `dangerouslySetInnerHTML`, network calls, `eval`, `Function`, web storage, `window.location`, and `document.cookie`. Check optional dependencies in the declaration and actual diff. Repeat the lock and catalog checks after tests.

## Checkout-independent bb lookup and hook authorization

1. **Dispatch binds a registered environment.** Resolve the Issue worktree to its canonical local Git root. Resolve exactly one ready bb environment for the dispatch project, local host, and that exact path. Use `bb environment list --project <id> --host <id> --status ready --limit 200 --offset <n> --json`, checking all pages within a bounded preflight and failing on incomplete or ambiguous results. Confirm the selected row with `bb environment show <id> --json`. Pass its ID via `bb thread spawn --environment <id>`. Record project, host, and environment IDs in the reservation and run. Before making the child active, verify that `bb thread show <tid> --json` returns the reserved identity and worktree binding. An unknown spawn outcome retains the pending reservation. A known child with mismatched inputs or metadata is invalid and read-only.
2. **Hooks resolve the thread before looking for scope.** For component runs and managed identities that the existing local legacy lookup cannot conclusively classify, use `bb thread show <BB_THREAD_ID> --json`. The installed CLI returns `thread.environmentId` and an embedded `environment` with the registered path. Use the returned thread ID, matching project and environment IDs, matching local host, and canonical Git root to locate `.runtime/gates/` in the registered worktree. Read the ledger there even when the hook process, payload, and proposed target originate in another checkout. Require the embedded binding to agree with the run. The ledger supplies role and scope. A component-shaped title or explicit marker can trigger denial when the ledger is unavailable. Neither grants authorization.
3. **Ground the lookup in the configured entrypoints.** Claude loads `hooks.py` from `CLAUDE_PROJECT_DIR`. Codex and Antigravity import it from the Git root of their hook process. Keep these entrypoints and put the lookup in shared `hooks.py`, using the existing read-only `policy.command` wrapper with the installed `BB_CLI` when available. Do not use the import root, payload `cwd`, target path, `BB_ENVIRONMENT_ID`, or manually injected `EB_COMPONENT_ONLY` to locate the authorizing worktree. For a candidate component write, resolve its effective working directory and each target, including both sides of a Codex move, against the independently established root. Require exact containment and allowlist membership. A foreign working directory, foreign target, ambiguous path, symlink escape, or aliased path is denied.
4. **Fail closed on unresolved managed identity.** For guarded operations, a missing, failed, timed-out, or inconsistent bb lookup cannot turn an unmatched `BB_THREAD_ID` into an unrestricted chat. Reject missing or invalid environment metadata, a wrong thread, project, environment or host, a nonlocal or noncanonical root, inconsistent binding, ambiguous ledger matches, or a component run without one valid active row. Preserve the existing pending-role guard during spawn handoff. A verified ordinary bb thread in its registered environment continues through normal authorization. Use one bounded `thread show` call per guarded hook that requires remote identity resolution, with no CLI calls for ordinary read fast paths. Read the ledger on every guarded component call.
5. **Preserve legacy paths.** Keep the established non-component path for an unambiguous local legacy role row or its recorded legacy pending parent. A row with component fields, malformed component metadata, or conflicts cannot qualify for that path. Keep ordinary non-bb use and explicit legacy `EB_ALLOWED_FILES` calls without managed component identity. An identified component write requires the bb-to-ledger binding even when the ledger is visible locally. Keep existing raw-launch, commit and push guards. Scoped component Dev cannot use `bb thread update`, `regenerate-title`, `edit-message`, `archive`, or `delete` to change thread metadata or state.

See [contracts.md](contracts.md) for observed CLI fields, local host evidence, and failure outcomes. Enforcement uses the updated configured hook wherever the operation originates. The cross-checkout regression must run that entrypoint from the other checkout.

## Ownership, completion, and audit

- **Ledger identity.** Record Issue, role, task, component kind and slug, normalized paths, baseline and dispatch commit IDs, project, environment and host IDs, thread ID, provider, and model. Compute `scope_digest` over the canonical dispatch scope, including both revisions and the environment binding. Use the digest for consistency and the title `#<issue> <role> <task> component:<kind>:<slug>:<digest12>` for corroboration. Title and next-turn model are mutable.
- **Reservation and revocation.** Under `_gate_lock`, reject any overlap in task, component, or case-folded allowed paths against both pending and active runs. Only explicit `active` status grants component writes. `done`, `retired`, `invalid`, missing status, `readonly`, or `verdict == "INVALID"` deny writes. Reject duplicate thread identities and ambiguous task matches. `verify-wave` selects exactly one active run per requested task and rejects unresolved reservations and terminal-only matches.
- **Replacement.** Require the exact old thread, matching Dev role family, task, mode, kind, and slug, and corroborate its bb metadata and environment. Incomplete cleanup aborts replacement and preserves active ownership. Confirmed cleanup retires the old run and clears any receipt before the replacement starts. Keep history for audit and model separation.
- **Verification receipt.** Require every selected run to deliver all mandatory outputs as regular files, with actual changes and a specimen that renders its component. Validate changed paths, staged content, shared-file rules, and bb metadata before tests. After tests, reacquire `_gate_lock` and verify the same runs, revisions, file set, file bytes, and shared rules. Reject stray tracked or untracked edits, staged and working-copy divergence, missing outputs, and post-test mutations. Atomically store a successful receipt bound to selected thread IDs, scope digests, dispatch `HEAD`, and the worktree snapshot. A failed recheck leaves no usable earlier receipt for that run.
- **`DONE`.** Under the same lock, resolve the exact active run, require its successful receipt to match the current revision and worktree, and freshly corroborate bb identity and completion under [contracts.md](contracts.md). A running, unknown, mismatched, or unverifiable response leaves ownership active. Record `verdict: "DONE"` and `status: "done"` together to revoke authorization before redispatch. A replacement earns its own receipt. Record all selected runs in a shared wave before staging or committing the verified content.
- **Audit.** Require valid completion receipts for `done` rows and corroborate recorded author metadata. Reject unresolved reservations, invalid rows, active component authors, stale revisions, and a dirty worktree. Preserve required page planning, current plan review, verified QA and final review, and model separation. Count retired and invalid component authors when excluding reviewer models.

Hooks guard direct supported tools. Wave verification checks changes from scripts and indirect shell writes. Hostile same-user execution remains outside the local boundary. Draft PR CI and fresh independent QA and final review inspect the pushed diff.

## Verification commands and worktree preparation

Run `npm test`, `npm run build`, and `npm run verify` from `design-system/` during Dev self-check and QA for both kinds. Also run `npm run affect:check` for a port.

- The component wave uses targeted Node tests from `design-system/`. For affect ports it additionally runs offline `npm run affect:check`, checks lock preservation, and requires exact four-way equality of `PINNED`, lock names, Python `REGISTRY` keys, and catalog `RegistrySpecimen` names. Repeat scope, output, and snapshot checks after tests.
- The offline browser equality command is `npm run build && python verify_affect.py`. After the build, `npm run verify` runs that verifier and `verify.py`. They serve `dist/` on loopback and require Playwright Chromium with `channel="chrome"`. The offline importer and Node tests do not exercise rendered equality.
- Begin with a clean component worktree. If design paused with edits, the orchestrator may checkpoint them without granting design approval, or stash the exact Designer-owned paths with `git stash push -u` and a unique Issue label. Record the matching stash object ID immediately. After `DONE` and the component commit, restore that object with `git stash apply --index <object-id>`. Retain the stash on conflict and pause before resuming design.

## Files and interfaces

- `orchestrator/gates.py` owns scope and content validation, shared bb metadata validation, receipt checks, component history and audit, and `verify_wave(repo: Path, issue: int, *, task_ids: list[str] | None = None, component_only: bool = False, call=None, base: str = "origin/main") -> dict`. The CLI always corroborates bb identity. Tests inject results at the CLI boundary.
- `orchestrator/hooks.py` resolves guarded calls to the authorizing worktree and enforces exact target matching. The configured Claude, Codex, and Antigravity hook entrypoints stay in place.
- `orchestrator/dispatch.py` owns environment preflight and binding, flags, prompts, reservation and replacement, and `record_verdict(repo: Path, issue: int, thread_id: str, verdict: str, *, call=policy.command) -> bool`. Use the existing lock and atomic ledger writer.
- `orchestrator/test_dispatch_and_hooks.py` extends the existing real Git and configured-hook subprocess harness. Use the recorded bb response shapes and existing targeted Node harness. Keep the first gates/hooks wave importable and green before dispatch integration.
- `docs/agents/DESIGN.md` documents exact commands, the registered environment precondition, authorization and outputs, full verification, stash recovery, and completion. `docs/agents/PROCESS.md` links the flow and stays within 250 lines. Update the Engineering process row in `docs/HANDOFF.md` and workflow assertions in `orchestrator/test_parallel_rules.py`.
- `docs/specs/features/issue-51/contracts.md` records the installed lookup and references the Issue #4 completion fixture. Materialize its sanitized lookup projection as `docs/specs/features/issue-51/fixtures/thread-environment.json`. Both implementation cards must reference the contract, fixture paths, and exact consumed JSON fields at the next task-card revision.

Keep three production files, three cards, and ten criteria. Bound dispatch listing and lookup time. Wave and audit scale by selected runs and changed files, with no bb call per file.

## Unproven assumptions

| Unknown | Owner (task-id) | Verify before | Fallback if unproven |
| --- | --- | --- | --- |
| Each configured provider hook can use the installed bb transport and local host binding in its actual hook process, including from checkout B | component-dispatch | Draft PR verification | Use the configured subprocesses with a fixture only at the CLI boundary, then confirm a read-only lookup in actual provider hook environments. Keep unresolved authorization closed and report any unavailable entrypoint. |
| A previously unpinned free upstream item fits the existing import format and allowed outputs, and passes the rendered catalog checks | component-dispatch | Merge | Use a disposable worktree. Hold merge if the browser check cannot run or the port requires an out-of-scope path. |

## Verification by acceptance criterion

1. Dispatch new custom and synthetic unpinned `rating-chip` affect cases without a page plan or review, with absent and draft UI specs. Reject `empty-state` on the pinned baseline. Confirm dispatch finds the registered Issue environment even from a different caller environment and pins the spawn to its ID.
2. Reject unrelated paths, custom shared-path aliases, and dedicated assets present at either recorded revision. Reject unrelated catalog, registry, verifier, and index changes. Starting with an otherwise valid affect port, change only the existing `text-field` retrieval date from `2026-12-20` to `2020-01-01`. Prove the new preservation check rejects it even when offline checking and name equality pass. Also reject altered top-level metadata, changed or removed retained entries, and a duplicate or extra new entry.
3. Preserve normal page planning and delivery gates. Reject Fast Track reclassification after component history while ordinary Fast Track still passes.
4. Reject missing or unreadable specifications, wrong or duplicate classifications, invalid or approved UI specs, and page planning artifacts.
5. Reject empty, duplicate, absolute, traversal, wildcard, Windows alias, and symlink-escape targets, and paths outside component scope.
6. Execute the configured Codex and Antigravity hooks from checkout B, with the ledger only in A and A’s `BB_THREAD_ID` as the sole role identifier. Use B’s process and payload directories, without injected component scope, project ID, or environment ID. Reject a same-named relative target in B, a foreign absolute target, and a Codex move with either endpoint out of scope. Execute the configured Claude hook and confirm exact writes in A. Exercise missing or malformed metadata, lookup errors, project, environment, host and path mismatches, pending and ambiguous ownership, and raw-launch, thread mutation, commit, and push guards. Keep legacy Antigravity writes and Codex patches green. Prove an ordinary confirmed bb thread and a known legacy role retain their existing paths.
7. Add positive custom and affect waves using the actual `Components` declaration and Hand-built anchor from `Catalog.tsx`. Reject insertion into another function, a missing specimen or wrong rendered component, test-only custom output, incomplete affect output, stale receipts, empty or ambiguous waves, staged divergence, and real post-test file mutations. Confirm the successful wave produces receipts for the checked runs only.
8. Reject overlapping active launches and incomplete cleanup. Use recorded identity fields to test idle success, archived idle, active or running, and unknown or mismatched responses. Verify `DONE` rejects stale or missing evidence. After valid `DONE`, deny the old author immediately and again after redispatch, and reject its receipt for the replacement.
9. Reject audit with unresolved ownership, invalid evidence, dirty tree, stale revision, missing current planning or reviews, or a repeated author model. Pass a clean lifecycle with all required evidence.
10. Check exact workflow commands, all design-system checks, exact stash restoration, Markdown links, and the process length limit.

Required repository checks are `ruff check --isolated orchestrator .agents/skills/eb-redteam-qa`, `python -B -m unittest discover -s orchestrator -t .`, `python -B -m orchestrator roles`, `python -B -m orchestrator gate precheck --fast`, and `node --test .github/scripts/issue-workflow.test.mjs`.
