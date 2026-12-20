### policy-tool
- **Goal:** Add `orchestrator/policy.py` exactly as in plan.md § `orchestrator/policy.py`, standard library only.
  - `POLICY`, `POLICY_SHA256`, `ROLES` and `PAIRS`.
  - `policy()`, with its three exact error messages.
  - `table()`, `command()`, `check_catalog()`, `cli_roles()` and `cli_bb_check()`.
  - In `.bb/roles.json`, remove only the `intake` and `incident` entries, change no other value, and update `POLICY_SHA256`.
- **Files:** `orchestrator/policy.py`, `.bb/roles.json`, `orchestrator/test_policy_tool.py`
- **Depends:** none
- **Criteria:** 4, 5, 7
- **Tests:**
  - `cli_roles` output matches `roles.json` for every role and fallback.
  - The current file returns 0.
  - With `POLICY` and `POLICY_SHA256` patched to temporary files, a shared pair model, a wrong digest, an extra role, a missing fallback and a same-provider fallback each return 1, naming the rule.
  - `check_catalog` reports a missing model through a fake `call`, and refuses outside bb.
  - `command` strips credential variables, using a fake `subprocess.run`.
  - An AST scan of `policy.py` finds no import of a removed module name.

### docs-process-phone
- **Goal:**
  - **`docs/agents/PROCESS.md`:** remove the `GRAPH.md` link on line 3, the Intake and Incident rows, the `eb-groom-issue` and `eb-qa-evidence` rows, and the sentence that the legacy graph accepts only two UI classes. Keep everything else unchanged.
  - **`docs/agents/PHONE.md`:** replace the whole content with the notice from plan.md § PHONE.md notice. It has no setup, commands or variables.
  - **`docs/agents/DEV_CONTRACT.md`:** do the graph-free rewrite from plan.md § DEV_CONTRACT.md.
  - **`docs/specs/README.md`:** remove the legacy-graph `UI` sentence and the `tasks.json` sentence. Keep the rest unchanged.
- **Files:** `docs/agents/PROCESS.md`, `docs/agents/PHONE.md`, `docs/agents/DEV_CONTRACT.md`, `docs/specs/README.md`
- **Depends:** none
- **Criteria:** 9, 10, 14
- **Tests:** none new. Covered by `test_no_graph` and QA's read.

### cli-and-removal
- **Goal:**
  - **CLI:** rewrite `orchestrator/__main__.py` as an argparse CLI with exactly `roles` (exits with `policy.cli_roles()`) and `bb-check` (exits with `policy.cli_bb_check()`). It imports only `policy`.
  - **Delete graph code:** `backend.py`, `bb.py`, `delivery.py`, `graph.py`, `phone.py`, `preflight.py`, `project_map.py`, `proof.py`, `reasons.py`, `recovery.py`, `sdd.py` and `tasks.py`.
  - **Delete the tests that import them:**
    - `test_attest`, `test_backend`, `test_bb`, `test_bb_cost`;
    - `test_ci`, `test_cli_diagnostics`, `test_cli_verdicts`;
    - `test_delivery`, `test_delivery_eol`, `test_design_roles`, `test_dev_preview`, `test_dispatch_evidence`;
    - `test_graph`, `test_graph_attest`, `test_handoffs`;
    - `test_phone`, `test_phone_budget`, `test_phone_diagnostics`, `test_phone_doc`, `test_phone_e2e`, `test_phone_limits`, `test_phone_stop`;
    - `test_pm_compact`, `test_pm_overflow`, `test_pm_recovery`, `test_pm_steps`;
    - `test_preflight`, `test_preview_for`, `test_project_map`, `test_public_text`;
    - `test_reasons`, `test_receipt_codes`, `test_tasks`, `test_turn_budget`.
  - **Trim `test_ui_spec_template.py`:** remove only the `sdd` import, `ready` helper, `ISSUE`/`CARDS` constants and `test_approved_copy_passes_and_draft_fails`; keep the three independent template tests unchanged.
  - **Leave byte-identical:** `checks.py`, `Verifier.Dockerfile`, `diagnostics.py`, `ruff.toml`, `__init__.py`, `test_checks.py`, `test_diagnostics.py`, `test_redteam.py` and `test_mcp.py`.
- **Files:** `orchestrator/__main__.py`, `orchestrator/` (deletions only: the listed modules and tests), `orchestrator/test_cli_tools.py`
- **Depends:** policy-tool
- **Criteria:** 1, 2, 7
- **Tests:**
  - `python -m orchestrator --help` lists exactly `roles` and `bb-check`.
  - `roles` exits 0.
  - `start` exits 2.
  - An AST scan of every remaining non-test module in `orchestrator/` finds no import of a removed module name.
  - The remaining unittest discover passes.

### skills-removal
- **Goal:**
  - Delete `.agents/skills/eb-groom-issue/`, `.agents/skills/eb-qa-evidence/`, `.claude/skills/eb-groom-issue/` and `.claude/skills/eb-qa-evidence/`.
  - In `scripts/setup-skills.py`, change `check_bundle` to verify `eb-redteam-qa/SKILL.md` and `eb-redteam-qa/scripts/check.py`, with the message `Offline bundle verified: project skill and Claude Code entries.` Leave the other behavior unchanged.
  - In `orchestrator/checks.py` `SUITE`, remove only the two skill paths from the ruff entry.
  - Delete `orchestrator/test_skills.py` and `orchestrator/test_local_skills.py`.
  - Add `orchestrator/test_local_skills_bundle.py`. It ports every case of the deleted `test_local_skills.py` (fresh-checkout install, Claude entries pointing at tracked skills, stale entry repair, drift detection) using only `eb-redteam-qa`, and asserts that the Claude entries list is exactly `["eb-redteam-qa"]`.
- **Files:** `.agents/skills/eb-groom-issue/` (delete), `.agents/skills/eb-qa-evidence/` (delete), `.claude/skills/eb-groom-issue/` (delete), `.claude/skills/eb-qa-evidence/` (delete), `scripts/setup-skills.py`, `orchestrator/checks.py`, `orchestrator/test_skills.py` (delete), `orchestrator/test_local_skills.py` (delete), `orchestrator/test_local_skills_bundle.py`
- **Depends:** cli-and-removal
- **Criteria:** 6, 15
- **Tests:**
  - `test_local_skills_bundle` passes.
  - `python scripts/setup-skills.py` (offline) succeeds.
  - `test_checks` and `test_redteam` pass unchanged.

### docs-agents
- **Goal:** Update the agent-facing docs so that none of them names a removed command, file or skill. They name `python -B -m orchestrator roles` and `bb-check` where the old commands were used.
  - **`AGENTS.md`:**
    - replace the Python-graph paragraph;
    - the command block becomes: `ruff check --isolated orchestrator .agents/skills/eb-redteam-qa`, `python -B -m unittest discover -s orchestrator -t .`, `python -B -m orchestrator roles` and `node --test .github/scripts/issue-workflow.test.mjs`;
    - repoint the delivery link to the PROCESS.md delivery step.
  - **`.bb/AGENTS.md`:** remove the legacy-graph paragraph.
  - **`.bb/skills/eb-workflow/SKILL.md`:** point 7 names only `roles` and `bb-check`, and drops the graph line.
  - **`CONTRIBUTING.md`:** repoint the fork-settings link to `docs/agents/BB.md` checkout setup.
  - **`docs/agents/BB.md`:** keep checkout setup and role settings, update the pin link to `orchestrator/policy.py`, remove `Intake` and `Incident` from the role table, and remove graph dispatch and the headless-backend section.
  - **`docs/agents/VERIFIER.md`:** describe the suite without the two skill directories.
  - **`docs/agents/SKILLS_INVENTORY.md`:** remove both legacy skills and the validator sentence.
  - **`docs/agents/LOCAL_SKILLS.md`:** use `python -B -m unittest orchestrator.test_local_skills_bundle`, and describe a single project skill.
- **Files:** `AGENTS.md`, `.bb/AGENTS.md`, `.bb/skills/eb-workflow/SKILL.md`, `CONTRIBUTING.md`, `docs/agents/BB.md`, `docs/agents/VERIFIER.md`, `docs/agents/SKILLS_INVENTORY.md`, `docs/agents/LOCAL_SKILLS.md`
- **Depends:** cli-and-removal
- **Criteria:** 9, 15
- **Tests:** none new. Covered by `test_no_graph` and QA's read.

### docs-history
- **Goal:**
  - **`docs/agents/HISTORY.md`:** create it. It says that #309 removed the deterministic graph, the old Telegram phone runner, the incident query and the offline proof. It links to `https://github.com/dystrophyless/earsburning/commit/<LAST_GRAPH_COMMIT>` and leaves the literal placeholder for the orchestrator, which fills it at delivery per plan.md § Historical note and SHA rule. It says ADR 0015 supersedes ADR 0001, and that the phone path is being rebuilt in #317.
  - **`docs/PROJECT.md`:** describe the single chat orchestrator, and add the course-deliverable mapping:
    - "orchestrator and agent loop" maps to the chat orchestrator with role threads;
    - "phone voice/text to development" maps to the bb phone path planned in #317, marked as not yet available;
    - "AI On-Call Responder" maps to the AWS on-call alert Lambda.
  - **`docs/HANDOFF.md`:** remove the graph recovery sentence in "Resume in a new session", rewrite the Engineering process, Phone pipeline and Skills rows, and update the bottom FinOps note. Graph Issues #52, #54, #95, #129, #130 and #162 are superseded. The phone path is rebuilt in #317.
  - **`README.md`:** replace the graph wording and keep the DEV contract link.
  - **`presentation/dev-info.md`** and **`presentation/slides.html`:** replace the graph, FinOps and phone-runner wording.
  - **`CHANGELOG.md`:** add one entry only.
- **Files:** `docs/agents/HISTORY.md`, `docs/PROJECT.md`, `docs/HANDOFF.md`, `README.md`, `CHANGELOG.md`, `presentation/dev-info.md`, `presentation/slides.html`
- **Depends:** docs-process-phone
- **Criteria:** 9, 11, 13
- **Tests:** none new. Covered by `test_no_graph` and QA's read.

### bootstrap-and-guard
- **Goal:**
  - **`scripts/bootstrap.py`:** drop the `proof` run, keep `roles`, and remove "graph" from the `--offline` help.
  - **Delete** `docs/agents/GRAPH.md`, `offline-trace.json`, `BACKEND.md`, `DELIVERY.md` and `FINOPS.md`.
  - **Add `orchestrator/test_no_graph.py`** exactly as in plan.md § Guard:
    - the pattern search over tracked files, with the allowlist and the exclusion of its own file;
    - the absence of the removed files;
    - the 40-hex SHA in HISTORY.md, with the `graph.py` check when the object is present and a skip otherwise;
    - `Superseded by ADR 0015` in ADR 0001;
    - no placeholder left in ADR 0015.

    The orchestrator makes both ADR edits and fills in the SHA before delivery.
- **Files:** `scripts/bootstrap.py`, `docs/agents/` (deletions only: `GRAPH.md`, `offline-trace.json`, `BACKEND.md`, `DELIVERY.md`, `FINOPS.md`), `orchestrator/test_no_graph.py`
- **Depends:** skills-removal, docs-agents, docs-history
- **Criteria:** 1, 2, 3, 8, 10, 11, 12, 14, 15
- **Tests:**
  - `test_no_graph`.
  - `python -B scripts/bootstrap.py --offline` succeeds without a proof run.
  - `git diff --stat origin/main -- infra .github/workflows` is empty.
  - CI is green on the PR head, after the orchestrator fills in the SHA and the ADR lines.

