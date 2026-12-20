## Goal

The owner (the AI & Agent Systems Engineer and project lead) currently has two orchestrators: the chat-session orchestrator, which runs role threads in bb, and the legacy deterministic Python graph. Keeping both doubles maintenance and confuses contributors and agents about which one is authoritative. After this change the deterministic graph, including its Telegram phone runner, is gone from the repository, and every managed change runs through the chat-session orchestrator in bb. The phone path is rebuilt on bb separately in #317 and is unavailable until then. Role-policy display and validation and the CI sandbox check stay as a small standalone tool. Course deliverables are documented against the chat orchestrator, the planned bb phone path (#317) and the AWS on-call alert Lambda, with a link to the last revision that contained the graph.

## Acceptance criteria

- [ ] The repository on the Issue branch contains no deterministic graph runner: no graph state machine, graph CLI commands (such as `start`, `proof` or graph recovery), graph run ledger code, or offline proof trace.
- [ ] The repository contains no phone incident-query code.
- [ ] The AWS alert and on-call Lambdas and their tests are unchanged, and their existing CI tests still pass.
- [ ] A standalone tool prints each role's provider, model, reasoning level and fallback from `.bb/roles.json`, matching the file.
- [ ] The standalone tool exits non-zero with a message naming the rule when `.bb/roles.json` breaks a role-policy rule (for example two roles that must use different models share one, or the recorded policy digest does not match). It exits zero for the current valid file.
- [ ] The CI sandbox check still runs the project checks in the isolated verifier container and fails the job when any check fails.
- [ ] The standalone tool imports nothing from removed graph, phone-runner or proof code, and its tests pass with that code absent.
- [ ] CI no longer runs graph tests or the offline proof. All remaining CI jobs pass on the PR head.
- [ ] AGENTS.md, PROCESS.md, the eb-workflow skill, PROJECT.md, HANDOFF.md, the skills inventory and the MCP or setup docs no longer instruct anyone to run removed commands. They name the standalone tool where the old `roles` and `bb-check` commands were used.
- [ ] A repository-wide search finds no remaining reference to the removed graph commands, files or docs, except an explicit historical note.
- [ ] A historical note links to the exact last `main` commit that contained the graph, the phone runner and the offline proof, and explains that ADR 0001 is superseded.
- [ ] ADR 0001 is marked superseded by the ADR that records this removal.
- [ ] The course-deliverable mapping in the docs maps "orchestrator and agent loop" to the chat orchestrator with role threads, "phone voice/text to development" to the bb phone path planned in #317 (marked as not yet available), and "AI On-Call Responder" to the AWS on-call alert Lambda.
- [ ] PHONE.md no longer describes the graph phone runner. It states that the phone path is being rebuilt on bb in #317 and is unavailable until then, and no doc tells anyone to start the removed Telegram runner.
- [ ] The legacy QA skills that exist only for the graph are removed or marked as no longer used, and no remaining doc tells a role to run them.

## Out of scope

- Merging PR #301 or changing its content. This work starts after it merges.
- Changing role models in `.bb/roles.json`. That is the separate model change that follows.
- The Telegram ↔ bb phone bridge, its limits and its plugin. That is #317, which follows this change.
- A phone incident query or any read-only incident diagnosis from Telegram.
- Changes to the AWS alert and on-call Lambdas, alarms or infrastructure.
- Rewriting Git history. Removed code stays reachable through history.
- Closing or reworking old graph Issues (#52, #54, #95, #129, #130, #162) beyond noting in HANDOFF that the graph removal supersedes them.

## Constraints

- Follow the mandatory workflow: one Issue, one branch `issue-<number>/<short-description>` from current `main` after #301 merges, Issue number in every commit, and one PR with `Closes #<number>`. The owner merges.
- Repository artifacts are in English. The brand is written "earsburning". Docs use role names only.
- Remaining Python follows the repository conventions (Python 3.11+, Ruff 0.14.14), and the CI required checks are not bypassed or weakened.
- Remaining tests that do not depend on removed code are not modified.
- UI: none
