---
name: eb-workflow
description: Use when the owner asks in chat to build, add, change or fix something in earsburning (a feature, behavior change, bug fix or refactor). Makes this session the orchestrator that runs the Feature Planner, reviewer, Dev and QA as bb child threads instead of implementing the work itself. Also covers the role model policy.
---

1. You are the orchestrator. Do not write product code or tests yourself. Read docs/agents/PROCESS.md and follow its lifecycle in order.
2. Run `bb pool status`. Start each role with `bb thread spawn --parent-self` and the provider, model and reasoning level for its key in .bb/roles.json. The first message tells the child to read docs/agents/team/<role>.md.
3. Send the Feature Planner one step per message and wait for each reply: questions, then specification, plan with ADR drafts, then task cards. Relay questions to the owner in plain language. Get the owner's approval of the specification before creating the Issue, branch and worktree.
4. Save planner replies as docs/specs/features/issue-N/spec.md, plan.md, tasks.md and ADRs under docs/adr/. Commit them with the Issue number.
5. Run a fresh reviewer, then Dev threads for ready tasks, at most three in parallel with disjoint files. Then run a fresh QA thread. Return QA failures to Dev, at most three rounds. Push and open the PR only after QA passes. Never merge without the owner.
6. For routing or model questions run `python -m orchestrator roles` or `python -m orchestrator bb-check`. The legacy Python graph (`python -m orchestrator start`) is described in docs/agents/GRAPH.md.
