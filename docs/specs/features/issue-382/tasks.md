### process
- Goal: Make the main process documents follow the new owner-decision, merge, research and spending rules.
  - In `PROCESS.md`, add the seven sections under "Rules to put in PROCESS.md" in `plan.md`, with their decisions unchanged: request flow (with the publication check), owner decisions, design pictures, merge rule, stuck team, quiet operation and research. Make links relative to `docs/agents/`.
  - The publication check runs before each publication: creating or editing an Issue, a comment, every branch push (files, screenshots and commit messages) and a PR title or body. Check for keys, private paths, personal addresses, private conversation text and account names.
  - In the merge rule, keep the `pending live` line: such a criterion does not block the merge, and the PR says `Refs #N` until the proof is recorded.
  - Research records a money estimate, not a cap. It ends only at its done criterion or time cap.
  - Do not repeat the paid work rule. Link to `PAID_SERVICES.md`, which another task rewrites.
  - Update the tracks table, diagram, roles text and lifecycle. Every track, including `S`, ends with fresh QA and a fresh final review of the same commit, then the merge rule. The handoff row is committed before QA, not after.
  - A second plan or design `BLOCK`, a third QA failure and three question rounds no longer go to the owner as disagreements. Questions use the planner's recommendations; the others follow the stuck rule.
  - In the design step and design changes, ask the owner to approve pictures only for `Owner pictures: yes`. Otherwise the orchestrator records `Approved by: team`. A custom component needs no approval.
  - In "Starting a role", add `--permission-mode auto`, and `full` for Antigravity.
  - In recovery, leave unexpected edits uncommitted and note them in the PR. `watch outage` no longer notifies.
  - Research with experiments, spending or more than one reply follows the research rules but starts no Dev.
  - In "Phone requests", say the bridge is paused until #385. Remove specification approval, send "understood" with `report question`, send `design` only for `Owner pictures: yes`, and merge by the merge rule.
  - In the workflow skill and `AGENTS.md`, replace approval and "do not merge" wording with short pointers to these sections. The merge rule also covers "do it yourself" work. Release arrives with #384; until then merged work is not live.
  - Replace the "Paid services" section of `AGENTS.md` with two or three sentences: estimate the whole task, ask once above 1 USD, use only the development key, save results, and see `PAID_SERVICES.md`. Do not mention the old command, caps or daily limit.
  - Keep what existing tests require: the model order, the `watch` commands, the recovery switch step order and labels, and the `## Phone requests` heading.
  - Remove these phrases, ignoring case and line breaks, and do not write them again: "merge without the owner", "never merge without", "owner approves", "approval of the specification", "approving the specification", "approving `spec.md`", "approve a specification", "after specification approval", "owner's approval confirms", "before `approval: yes` on the specification", "owner reviews and merges", "a human merges", "owner decides", "owner approval before assigning", "owner-approved custom component", "paid-keys", "0.50 USD", "at its cap". For pictures, write "ask the owner to approve".
  - Never write "orchestrator" directly followed by "start", "resume", "recover", "alert", "phone", "trace", "retire" or "proof". An existing test rejects it.
- Files: `docs/agents/PROCESS.md`, `.bb/skills/eb-workflow/SKILL.md`, `AGENTS.md`
- Depends: none
- Criteria: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21
- Tests: None here. Run the existing orchestrator tests; `rule-tests` checks the new wording.

### role-files
- Goal: Make the role instructions match the new rules.
  - `pm.md`: ask only product questions, and only when the answer changes the result. Decide technical choices yourself, and take your recommendations after three rounds. The specification's Constraints end with `Track:`, `UI class:` and `Owner pictures: yes|no`, each on its own line. `yes` means a new screen, or a redesign that changes an existing screen's layout or main flow. The owner does not approve the specification.
  - `reviewer.md`: keep the plan review and add two modes, both using the existing `VERDICT: PASS | PASS WITH NOTES | BLOCK` format.
    - Final change review: inputs are the Issue number, spec path, head SHA and `git diff origin/main...<sha>`. State the SHA reviewed. Block on missing required behavior; a security or data-loss problem; a removed or loosened test, workflow or check that no approved criterion requires; or user-data deletion, or a new price or promise on the site, without a recorded owner decision.
    - Research direction review: inputs are the question, done criterion, money estimate, time cap, findings on existing practice and the planned direction. Block when one of these records or the study of existing practice is missing, or the direction cannot answer the question. A zero estimate is valid. Do not block on cost alone. Review the direction, not each experiment.
  - `dev.md`, `pm.md`, `qa.md`: use one rule for tests. "Never modify or delete existing tests, except an existing test or assertion for behavior an approved criterion removes, when the plan names it."
  - `qa.md`: state the head SHA you verified, and cite the recorded design approval whether it is the owner's or the team's. A criterion the plan names as provable only after merge is reported as `pending live`, not `pass`; it does not fail the verdict, and the PR says `Refs #N` until confirmed.
  - `designer.md`: a declined or impossible component follows the stuck rule in `PROCESS.md`, not a wait for the owner's agreement.
  - Do not use these phrases: "owner approves", "approval of the specification", "approving the specification", "owner reviews and merges", "owner decides". Never write "orchestrator" directly followed by "start", "resume", "recover", "alert", "phone", "trace", "retire" or "proof".
- Files: `docs/agents/team/pm.md`, `docs/agents/team/reviewer.md`, `docs/agents/team/dev.md`, `docs/agents/team/qa.md`, `docs/agents/team/designer.md`
- Depends: none
- Criteria: 1, 2, 3, 4, 5, 6, 7, 11, 12, 13, 14, 15
- Tests: None here; `rule-tests` checks the wording.

### reference-docs
- Goal: Remove outdated approval rules from the supporting documents. Point to `PROCESS.md` instead of repeating its rules.
  - `BB.md`: the design step follows Issue creation without specification approval. Only `Owner pictures: yes` needs the owner to approve the design. Keep the model order unchanged.
  - `docs/specs/README.md`: Constraints also carry `Owner pictures: yes|no`, and there is no owner approval of the specification. Require the content to be cleaned of keys, private paths, personal addresses, private conversation text and account names before each publication: every Issue write or comment, every branch push and the PR text. A check just before merge is too late.
  - `ui-spec-template.md`: the status comment says the orchestrator sets `Approved` after the owner approves the pictures, or after the Critic passes when `Owner pictures: no`. The Approval section gains `Approved by: <owner or team>`. Keep exactly one line starting with `Status:` (`Status: Draft`) and the four revision log columns.
  - `PHONE.md`: the bridge is paused and must not be run until #385, because its fixed messages predate these rules. Remove specification approval. The team merges; release is not available from a chat.
  - `README.md`: in the AI-Native pipeline, the team merges after checks, QA and final review. Replace the human gate and its approval label in the diagram. Release is still a manual step until #384.
  - `docs/PROJECT.md`: releases are still run by hand on the server until #384, and merged work is not live.
  - Do not use these phrases: "owner approves", "approval of the specification", "approve a specification", "after specification approval", "owner's approval confirms", "before `approval: yes` on the specification", "a human merges", "merge without the owner". Never write "orchestrator" directly followed by "start", "resume", "recover", "alert", "phone", "trace", "retire" or "proof".
- Files: `docs/agents/BB.md`, `docs/specs/README.md`, `docs/specs/ui-spec-template.md`, `docs/agents/PHONE.md`, `README.md`, `docs/PROJECT.md`
- Depends: none
- Criteria: 2, 5, 10, 12
- Tests: None here. The existing template and watchdog document tests must still pass.

### watchdog-quiet
- Goal: Stop watchdog notifications about retries, model switches and replacements.
  - In `watchdog.py`, stop notifying from the replaced-chat cleanup (`sweep`), the outage path (`_outage`), the rejected-start path ("Replacement not starting") and the waiting phone record (`flag_wait`). Keep state flags, log lines, return values and exit codes. Update docstrings and help text that promise a notification.
  - Only `stop_at_cap` still notifies. Its body must be exactly: "3 replacements in 24h still fail. Options: (1) wait 24h and retry: free, slower; (2) cancel: free, work stays unfinished. Recommended: 1. Reply in that chat."
  - In the replacement message, add a step to run `bb push-notifications thread "$BB_THREAD_ID" --level input-only`. Replace the current step 6 text with: "Count only approvals and owner decisions in messages the owner actually sent. Keep waiting for a pending owner decision. Merge when the merge rule in docs/agents/PROCESS.md passes." The word "approvals" must stay: an existing safety assertion requires it and must pass unchanged.
  - In the two existing test files, change only assertions that expect a removed notification, including the `push-notifications send` entry in the handover call-order assertion. The approved plan names this exception. Change nothing else.
  - In `WATCHDOG.md`, say that only the handover cap notifies, and that other failures show in `watch status`. Keep the automation commands it documents.
  - Do not write the word "incident" in `watchdog.py`. An existing test rejects it.
- Files: `orchestrator/watchdog.py`, `orchestrator/test_watchdog.py`, `orchestrator/test_bridge_watchdog.py`, `docs/agents/WATCHDOG.md`
- Depends: role-files
- Criteria: 7, 9, 10, 12
- Tests: No new tests here; `rule-tests` adds them. The updated existing tests must pass.

### spending
- Goal: Remove the spending limits from #381 and keep a short written rule.
  - Delete `orchestrator/paid_keys.py` and `orchestrator/test_paid_keys.py`, and remove the `paid-keys` dispatch from `__main__.py`. The plan names this test deletion as an approved exception. Do not replace the command.
  - Keep `docs/product/decider/pilot.py` and `orchestrator/test_paid_results.py` unchanged: paid results are still saved as they arrive.
  - Rewrite `PAID_SERVICES.md` as a short guide titled "Paid services", keeping its path:
    - the rules under "Paid work rule" in `plan.md`, unchanged;
    - the services table, with OpenRouter shown as the development key on a prepaid balance;
    - the section on saving results;
    - the owner's one-time list: revoke old keys (keep the current text, including leaving a server key in place); fund a separate development organization with an amount the owner chooses, no automatic top-up, no invoicing and no provider keys of its own; create the development key with no limit and no reset (remove the limit if a key already has one), save it as `EB_DEV_OPENROUTER_API_KEY` and restart bb; revoke any temporary test key and remove its variable; clear AWS sessions (keep the current text);
    - the pending checks: no other paid credential, AWS, GitHub, providers and server SSH (keep their current text), plus the owner confirming that the key has no limit and automatic top-up is off. Drop the refusal test.
  - Link to the new spending ADR's file only if it already exists in `docs/adr/`; otherwise name no ADR.
  - Do not write "paid-keys", "0.50 USD" or "at its cap" in the guide.
- Files: `orchestrator/paid_keys.py`, `orchestrator/test_paid_keys.py`, `orchestrator/__main__.py`, `docs/agents/PAID_SERVICES.md`
- Depends: role-files
- Criteria: 6, 12, 17, 18, 19, 20, 21
- Tests: No new tests here; `rule-tests` adds them. The existing result-saving tests must pass.

### rule-tests
- Goal: Add one test file that guards the new behavior and wording.
  - Reuse the fake bb setup by importing the `test_watchdog` module and subclassing its `Base`, without importing test classes by name.
  - Instruction files to scan: `AGENTS.md`, `README.md`, `CONTRIBUTING.md`, `.bb/AGENTS.md`, `.bb/skills/eb-workflow/SKILL.md`, `docs/agents/PROCESS.md`, `BB.md`, `PHONE.md`, `WATCHDOG.md` and `PAID_SERVICES.md` in `docs/agents/`, every file in `docs/agents/team/`, `docs/specs/README.md`, `docs/specs/ui-spec-template.md` and `docs/PROJECT.md`.
  - Ignoring case and collapsing line breaks and spaces, none may contain: "merge without the owner", "never merge without", "owner approves", "approval of the specification", "approving the specification", "approving `spec.md`", "approve a specification", "after specification approval", "owner's approval confirms", "before `approval: yes` on the specification", "owner reviews and merges", "a human merges", "owner decides", "owner approval before assigning", "owner-approved custom component", "paid-keys", "0.50 USD", "at its cap".
  - Run the checks in `AGENTS.md`. Report a failure in another task's file instead of editing that file.
- Files: `orchestrator/test_owner_rules.py`
- Depends: process, role-files, reference-docs, watchdog-quiet, spending
- Criteria: 2, 3, 7, 10, 12, 18
- Tests:
  - A handover and a full outage send no notification.
  - The handover cap sends exactly one, with a body of at most 180 characters that contains "Options:" and "Recommended:".
  - The scanned files contain none of the listed phrases, and `PROCESS.md` contains the `gh pr merge` command with `--match-head-commit`.
  - `orchestrator/paid_keys.py` is absent and the CLI rejects `paid-keys`.
