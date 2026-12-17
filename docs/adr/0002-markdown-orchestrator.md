# ADR 0002. Orchestrate managed work from the chat session with Markdown roles

Status: Accepted. Issue #166. Supersedes [ADR 0001](0001-managed-graph.md) for work started from chat.

## Context

ADR 0001 placed orchestration in a Python state machine. It started only from an explicit command or Telegram. In practice the owner writes feature requests in a bb chat. That session had no route to the graph, so it implemented the work itself. The planner also never asked the owner clarifying questions. The referenced AI Shipping Blog approach makes the main chat session the orchestrator. Roles are described in Markdown files.

## Decision

- [AGENTS.md](../../AGENTS.md) tells a chat session that an owner's feature or change request makes it the orchestrator. It follows [the engineering process](../agents/PROCESS.md) and never implements the work itself.
- Each role runs as a bb child thread on the model from [.bb/roles.json](../../.bb/roles.json) and reads its own file in [docs/agents/team/](../agents/team/).
- The planner works one step per message: clarifying questions, then specification, plan with ADR drafts, then task cards. The owner approves the specification before the Issue is created.
- Routing, retries and limits are written as rules in the process document, not code.
- The Python graph stays for the offline proof, the Telegram path and in-flight runs. See [GRAPH.md](../agents/GRAPH.md).

## Alternatives

- **Keep the Python graph and add a chat command.** The owner would still need an extra step. Also the graph cannot pause to ask questions.
- **Claude Code Workflow scripts.** These are background JavaScript orchestration that runs Claude models only. They cannot run the GPT roles in the policy or stop for the owner's answers.
- **Adopt spec-kit wholesale.** It would add its own slash commands and folders next to our process. We keep its useful parts instead: clarification first, then separate specification, plan and tasks steps.

## Consequences

- A feature request in chat starts the process without an extra command. Each role is visible as its own bb thread.
- The orchestrator is a model, so it can skip a rule. Code no longer enforces role models, budgets, task validation and the protected-file check. They depend on the instructions and on owner review of the PR. Add a script check later if a rule is broken repeatedly.
- Token and cost limits are replaced by round limits: three question rounds, one plan correction and three QA rounds.
