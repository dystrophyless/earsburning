UI: none

# Plan for #309: remove the deterministic graph

## Approach

1. **Strip the `orchestrator/` package down to role tools.** The directory keeps its name, so that the surviving tests (`test_checks`, `test_diagnostics`, `test_redteam`, `test_mcp`), the CI paths and `checks.SUITE` stay valid without edits. After the change it holds:
   - `roles`: offline role-policy display and validation;
   - `bb-check`: role catalog check inside bb;
   - the CI sandbox verifier (`checks.py` and `Verifier.Dockerfile`);
   - `diagnostics.py`, kept unchanged for #317.
2. **Delete the graph and everything that exists only for it:**
   - the state machine and journal;
   - the old Telegram phone runner and the incident query;
   - the offline proof and its trace;
   - recovery;
   - the delivery adapter, planning-artifact writer, task parser, project map, stop-reason codes, preflight and the headless backend;
   - every test that imports any of these.
3. **Remove the graph-only roles `intake` and `incident` from `.bb/roles.json`.** No other value changes. The pinned digest is updated.
4. **Remove the legacy QA skills `eb-groom-issue` and `eb-qa-evidence` everywhere:**
   - the `.agents/skills/` and `.claude/skills/` entries;
   - the `scripts/setup-skills.py` bundle check;
   - the `checks.SUITE` paths;
   - `test_skills` and `test_local_skills`.

   `test_local_skills` is replaced by a new test with the same installer coverage for `eb-redteam-qa` only.
5. **Update the docs and bootstrap.**
   - PHONE.md becomes a short notice that the phone path is being rebuilt on bb in #317 and is unavailable until then.
   - Add a historical note with the exact last `main` commit that contained the graph.
   - Add ADR 0015, which supersedes ADR 0001.
   - Add a guard test that keeps removed references from coming back.

## Files

### Deleted

- `orchestrator/` code: `backend.py`, `bb.py`, `delivery.py`, `graph.py`, `phone.py`, `preflight.py`, `project_map.py`, `proof.py`, `reasons.py`, `recovery.py`, `sdd.py`, `tasks.py`.
- `orchestrator/` tests that import removed code or removed skills:
  - `test_attest`, `test_backend`, `test_bb`, `test_bb_cost`;
  - `test_ci`, `test_cli_diagnostics`, `test_cli_verdicts`;
  - `test_delivery`, `test_delivery_eol`, `test_design_roles`, `test_dev_preview`, `test_dispatch_evidence`;
  - `test_graph`, `test_graph_attest`, `test_handoffs`;
  - `test_phone`, `test_phone_budget`, `test_phone_diagnostics`, `test_phone_doc`, `test_phone_e2e`, `test_phone_limits`, `test_phone_stop`;
  - `test_pm_compact`, `test_pm_overflow`, `test_pm_recovery`, `test_pm_steps`;
  - `test_preflight`, `test_preview_for`, `test_project_map`, `test_public_text`;
  - `test_reasons`, `test_receipt_codes`, `test_skills`, `test_local_skills`, `test_tasks`, `test_turn_budget`.

  `test_ui_spec_template.py` is kept with only its `sdd`-dependent helper, import and approval-integration test removed; its three independent template tests remain unchanged.
  The policy assertions from `test_design_roles` are covered again in `test_policy_tool`.
- Skills: `.agents/skills/eb-groom-issue/`, `.agents/skills/eb-qa-evidence/`, `.claude/skills/eb-groom-issue/` and `.claude/skills/eb-qa-evidence/`.
- Docs: `docs/agents/GRAPH.md`, `offline-trace.json`, `BACKEND.md`, `DELIVERY.md` and `FINOPS.md`. They describe only the graph runner, its backend, its delivery adapter and its run costs. Inbound links are repointed.

### Kept unchanged

- `orchestrator/checks.py` (except `SUITE`), `Verifier.Dockerfile`, `diagnostics.py`, `ruff.toml` and `__init__.py`.
- The tests `test_checks`, `test_diagnostics`, `test_redteam` and `test_mcp`.
- `eb-redteam-qa` in both skill folders.
- All of `infra/`.
- `.github/workflows/agent-checks.yml`. It has no proof step of its own: the proof runs through `scripts/bootstrap.py --offline`, and the graph tests disappear from unittest discover once they are deleted. Lint, the verifier step, xenon, vulture and the Lambda tests keep working on the remaining files.

### Changed

- `orchestrator/__main__.py`: rewritten with only `roles` and `bb-check`.
- `orchestrator/checks.py` `SUITE`: drop `.agents/skills/eb-groom-issue` and `.agents/skills/eb-qa-evidence` from the ruff entry.
- `.bb/roles.json`: `intake` and `incident` removed.
- `scripts/setup-skills.py`: `check_bundle` verifies `eb-redteam-qa`.
- `scripts/bootstrap.py`: drop `proof`, keep `roles`.
- **Agent docs:**
  - `AGENTS.md`: the runner paragraph, the command block and the delivery link.
  - `.bb/AGENTS.md`: the legacy-graph paragraph.
  - `.bb/skills/eb-workflow/SKILL.md`: point 7.
  - `CONTRIBUTING.md`: the fork-settings link.
  - `docs/agents/BB.md`: graph dispatch and backend sections.
  - `docs/agents/VERIFIER.md`: the suite description.
  - `docs/agents/SKILLS_INVENTORY.md`: the legacy skills.
  - `docs/agents/LOCAL_SKILLS.md`: the test command and the bundle wording.
- **Process and phone docs:**
  - `docs/agents/PROCESS.md`: the Intake, Incident and legacy-skill rows, and the graph `UI: minor` sentence.
  - `docs/agents/PHONE.md`: the rebuild notice.
  - `docs/agents/DEV_CONTRACT.md`: graph-free rewrite.
  - `docs/specs/README.md`: the two graph sentences.
- **Project state and presentation:** `docs/PROJECT.md`, `docs/HANDOFF.md`, `README.md`, `CHANGELOG.md` (new entry only), `presentation/dev-info.md` and `presentation/slides.html`.
- **Historical note and ADRs:**
  - New `docs/agents/HISTORY.md`.
  - `docs/adr/0001-managed-graph.md`: the status line, edited by the orchestrator.
  - `docs/adr/0015-remove-deterministic-graph.md`, saved by the orchestrator.

### New code

- **`orchestrator/policy.py`.**
- Tests: `test_policy_tool.py`, `test_cli_tools.py`, `test_local_skills_bundle.py` and `test_no_graph.py`.

## Interfaces

### `orchestrator/policy.py`

Standard library only. It imports nothing else from `orchestrator`.

- **Constants:**
  - `POLICY = <repo>/.bb/roles.json` and `POLICY_SHA256`;
  - `ROLES = frozenset({"pm","consistency_review","dev","qa","designer","design_critic"})`;
  - `PAIRS = (("dev","qa"),("pm","consistency_review"),("designer","design_critic"))`.
- **`policy() -> dict`** raises `RuntimeError` with exactly one of these messages:
  - `"Unreviewed role policy"`: the role set differs from `ROLES`, or `sha256(json.dumps(roles, sort_keys=True))` differs from the pin;
  - `"Invalid role settings: <role>"`: the keys differ from provider, model, reasoning and fallback. Also when a setting fails validation: provider not in `{"claude-code","codex"}`, model not matching `[a-z0-9][a-z0-9.-]+`, or reasoning not low, medium or high. Also when the fallback provider equals the primary provider;
  - `"<author> and <reviewer> share a model"`: a pair shares a model on any route.
- **`table(roles) -> list[str]`:** one line per role, sorted by role name: `role provider/model reasoning -> fallback provider/model reasoning`.
- **`command(*args, prompt=None, timeout=30) -> dict`:** ported from the current `bb.command`. It keeps the Windows Node entry point, strips the `EB_`, `GH_`, `GITHUB_`, `ANTHROPIC_`, `OPENAI_` and `OPENROUTER_` variables from the child environment, parses `--json`, and raises `RuntimeError("bb <a> <b> failed")` on a non-zero exit.
- **`check_catalog(roles, call=command) -> dict`:** the current behavior.
  - It requires `BB_ENVIRONMENT_ID`, and otherwise raises `"Run in a bb project thread"`.
  - It checks every primary and fallback against `bb provider models <provider> --environment <id>`, and raises `"Unavailable model or reasoning for <role>"` when one is missing.
- **`cli_roles() -> int`:** prints the table and returns 0. On `RuntimeError` it prints `Role policy error: <message>` to stderr and returns 1.
- **`cli_bb_check() -> int`:** the same for `check_catalog(policy())`.

### `orchestrator/__main__.py`

- argparse with exactly `roles` and `bb-check`. It exits with `cli_roles()` or `cli_bb_check()`.
- It imports only `policy`.
- `python -m orchestrator start` (or any other removed command) is an argparse error with exit 2.

### Historical note and SHA rule

- `docs/agents/HISTORY.md` and `docs/adr/0015-remove-deterministic-graph.md` link to `https://github.com/dystrophyless/earsburning/commit/<sha>` with the same full 40-character SHA.
- Before running the guard and QA:
  1. fetch `origin`;
  2. sync the Issue branch with `origin/main` (merge or fast-forward);
  3. set `<sha> = git rev-parse origin/main`;
  4. verify that `git cat-file -e` succeeds for `<sha>:orchestrator/graph.py`, `<sha>:orchestrator/phone.py`, `<sha>:orchestrator/proof.py` and `<sha>:docs/agents/offline-trace.json`;
  5. write the full 40-character SHA into both `HISTORY.md` and ADR 0015 and mark ADR 0001 `Superseded by ADR 0015`;
  6. commit with the Issue number.
- **If `main` advances before the owner merges**, repeat this sync, SHA update and verification before asking for the merge.

### Guard (`orchestrator/test_no_graph.py`)

- **Search.** It runs `git -c safe.directory=<ROOT> ls-files` (so it works inside the UID 65534 verifier container) and searches tracked files for these patterns:
  - `orchestrator (proof|start|resume|trace|retire|recover|alert|phone)`
  - `-m orchestrator (start|resume|trace|retire|recover|alert|proof|phone)`
  - `GRAPH\.md`, `offline-trace`, `BACKEND\.md`, `DELIVERY\.md`, `FINOPS\.md`
  - `orchestrator/(graph|phone|backend|delivery|proof|bb|preflight|tasks|sdd|recovery|reasons|project_map)\.py`
  - `eb-groom-issue`, `eb-qa-evidence`
  - `legacy (Python )?graph`

  It fails on any hit outside this explicit historical allowlist: `CHANGELOG.md`, `docs/adr/0001-managed-graph.md`, `docs/adr/0002-markdown-orchestrator.md`, `docs/adr/0012-designer-and-blind-design-critic.md`, `docs/adr/0015-remove-deterministic-graph.md`, `docs/specs/features/`, `docs/agents/HISTORY.md`, `docs/agents/bootstrap-review.md`, `docs/product/eng-review.md`, and its own file.
- **Removed files.** It asserts that the removed modules, docs and skill folders are absent, and no `incident` reference exists in non-test `orchestrator/` modules.
- **HISTORY.md and ADRs.** It asserts that `docs/adr/0001-managed-graph.md` contains `Superseded by ADR 0015`, that neither `HISTORY.md` nor `ADR 0015` contains `<LAST_GRAPH_COMMIT>`, and that both link to the same 40-hex commit SHA. When that commit exists locally (`git cat-file -e`), it asserts that the commit contains `orchestrator/graph.py`, `orchestrator/phone.py`, `orchestrator/proof.py` and `docs/agents/offline-trace.json`. CI's shallow clone lacks the object, so there the object check is skipped without failing.

### PHONE.md notice

PHONE.md keeps its title and contains only:

- a statement that the Telegram phone runner was removed with the deterministic graph in #309;
- that the phone path is being rebuilt on bb in #317 and is unavailable until then;
- a link to `docs/agents/HISTORY.md`.

It has no setup, command or environment-variable instructions.

### DEV_CONTRACT.md

- Keep the title and the deployment-side requirements: inputs, timeouts, isolation and secrets, teardown, and what is not covered.
- Remove the graph runner sections ("What the runner reads", "Blocking `await_human`") and the links to `delivery.py` and `DELIVERY.md`.
- State that QA and the orchestrator check DEV evidence for the exact PR head as part of PROCESS.md delivery.

`infra/standing/main.tf` keeps linking to it.

## Risks and edge cases

- **Removing two roles changes the policy digest.** The follow-up model change needs a rebase.
- **The global eb-workflow skill copy** (bb-global-skills) is outside the repository. The orchestrator refreshes it after merge.
- **CI clones shallowly.** The guard cannot prove locally in CI that the recorded SHA contains `graph.py`. The orchestrator verifies this at delivery with `git cat-file`, and the guard does the same wherever the object is present.
- **Owner-visible old Issues** (#52, #54, #95, #129, #130, #162) are only noted in HANDOFF as superseded.
- **Docs outside the allowlist that still mention the graph** fail the guard. That is intended: Dev fixes the doc, not the allowlist.
- **xenon and vulture** keep scanning `orchestrator`. `policy.py` must stay small, and `diagnostics.py` is unchanged. Vulture at confidence 100 does not flag unused functions.

## Verification (criterion → evidence)

1. `test_no_graph`: removed modules absent. `test_cli_tools`: `--help` lists exactly `roles` and `bb-check`, and `start` exits 2.
2. `test_no_graph`: `phone.py` and the incident code are absent. A search for `incident` in `orchestrator/` finds nothing.
3. `git diff --stat origin/main -- infra` is empty, and the CI Lambda steps pass.
4. `test_policy_tool`: the table matches `roles.json`.
5. `test_policy_tool`: temporary policies with a shared pair model, a wrong digest, an extra role, a missing fallback and a same-provider fallback each exit 1 naming the rule. The current file exits 0.
6. The CI verifier step runs unchanged, and `test_checks` passes unchanged.
7. `test_policy_tool` and `test_cli_tools`: AST scans of `policy.py` and `__main__.py` find no import of a removed module name. The tests pass with those modules deleted.
8. CI on the PR head: unittest discover contains no graph tests, `bootstrap.py --offline` runs no proof, and all jobs are green.
9. QA reads the listed docs. `test_no_graph` search.
10. `test_no_graph` search.
11. `test_no_graph`: a full 40-character SHA, containing `graph.py` when available. The orchestrator's delivery check.
12. `test_no_graph`: the ADR 0001 line.
13. QA reads the PROJECT.md mapping.
14. QA reads PHONE.md. `test_no_graph`: no runner command anywhere.
15. The skill folders are absent, `test_local_skills_bundle` passes, and the search finds no hits.

