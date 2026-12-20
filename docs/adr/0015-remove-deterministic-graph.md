# 0015: Remove the deterministic graph

Status: Accepted (supersedes ADR 0001)

## Context

ADR 0001 introduced a deterministic Python graph that ran the engineering roles, kept a run journal and published Issues and PRs. ADR 0002 moved managed work from chat to a chat-session orchestrator with Markdown role threads in bb, but kept the graph for the offline proof, the Telegram phone path and the read-only incident query. Keeping two orchestrators doubled maintenance, duplicated role rules in code and in Markdown, and left contributors and agents unsure which one is authoritative. The phone path had never run live. Production incident alerts with an AI diagnostic packet already run independently as AWS Lambdas.

## Decision

- **Remove the graph and everything that exists only for it:**
  - its journal, offline proof and recovery;
  - its delivery adapter and headless backend;
  - the old Telegram phone runner and the incident query;
  - the two QA skills that existed only for it.

  The last `main` revision that contains them is [`a14aa43`](https://github.com/dystrophyless/earsburning/commit/a14aa43faead2a91e75359e8db10c44cf4defabe). At delivery, after the final sync of the Issue branch with `origin/main`, the orchestrator verifies that this commit contains `orchestrator/graph.py`, `orchestrator/phone.py`, `orchestrator/proof.py` and `docs/agents/offline-trace.json`, and repeats the step if `main` advances before the merge.
- **All managed work runs through the chat-session orchestrator of ADR 0002.**
- **The phone path is unavailable until it is rebuilt on bb in #317.** PHONE.md says so.
- **The `orchestrator/` package keeps its name and holds only role tools:** `roles` (policy display and validation), `bb-check` (catalog check), the CI sandbox verifier, and private diagnostics for later use. Keeping the name leaves the surviving tests and CI paths valid.
- **`.bb/roles.json` lists only the roles that PROCESS.md runs.** The graph-only roles `intake` and `incident` are removed.
- **A guard test keeps removed commands, files and skills from reappearing** outside an explicit history allowlist.

## Consequences

- One source of truth for how roles run, less code, and faster CI.
- Course deliverables map as follows: the agent loop is the chat orchestrator with role threads, phone to development is the bb phone path planned in #317 (not yet available), and AI On-Call Responder is the AWS on-call alert Lambda. The old graph stays auditable at the linked revision.
- No phone requests are possible until #317 ships. The AWS alerts with their AI diagnostic are unaffected.
- Model-routing and pricing code from the graph is gone. Role fallbacks follow the eb-workflow skill.
- The pinned policy digest changes, so the follow-up model change must rebase on it.
- Old graph Issues and in-flight graph runs are superseded. Private run ledgers stay outside Git and are no longer readable with repository tools.
