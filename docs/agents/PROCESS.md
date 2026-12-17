# Engineering process

This is the bootstrap for [Issue 37](https://github.com/dystrophyless/earsburning/issues/37). It covers engineering automation tasks only. The coordinator follows the [Zoomcamp role model](https://aishippingblog.com/p/ai-native-development-specifications) and [parallel execution guidance](https://aishippingblog.com/p/coding-agent-building-blocks-reusable). Each new Issue has a separate worktree, branch and PR. Only run independent scopes concurrently. Serialize integration and recheck the head before merge.

## Try it without credentials

Run `python -B -m orchestrator proof` from this checkout. Compare the result with [the recorded offline run](offline-trace.json). The injected bug treats a repeated observation as a change. A real Python subprocess rejects the first candidate with exit 1, even though the scripted QA role approves it. The second candidate uses strict comparison and passes with exit 0. Role decisions and delivery are fixtures. Neither the zero usage nor the final wait represents a live model or deployment.

## Lifecycle

```mermaid
flowchart TD
    Issue[Labeled Issue] --> intake
    intake -->|pass| pm
    intake -->|reject or clarify| stop[Return to owner]
    pm -->|complete checklist| eng_review
    eng_review -->|revise within budget| pm
    eng_review -->|invalid task plan, within budget| eng_review
    eng_review -->|pass with task plan| dev[Dev wave: up to 3 independent tasks in parallel]
    dev -->|tasks left| dev
    dev -->|all tasks done| qa[Checks and fresh QA with security review]
    qa -->|fail within budget: reopen failed tasks| dev
    qa -->|pass| deploy_dev[Scan and publish partial PR]
    deploy_dev --> await_dev
    await_dev -->|Verified deployment for current SHA| await_human
    await_human -->|Manual release only| prod[External production process]
    eng_review -->|no retries| escalate
    qa -->|no retries| escalate
```

- Intake challenges necessity. PM produces the checklist and keeps all public checkbox criteria. The architect checks feasibility, risks and proof. Each role runs in a fresh bb thread or headless process. Intake, PM, Architect and QA receive the original Issue. Dev receives the scoped inputs described below.
- The architect splits the plan into at most 12 small tasks in a `json tasks` block. Each task lists the files it owns, its dependencies, the criteria it covers and the minimal tests. [tasks.py](../../orchestrator/tasks.py) rejects shared files, cycles, uncovered criteria, unsafe paths and tasks too large for one context window, and sends an invalid plan back to the architect.
- The plan check also rejects protected verification paths, private paths, linked directories and existing tests. The size estimate covers what a Dev receives: its files, the spec and Issue, its card and a capped QA report.
- Each Dev node is one wave: up to three tasks whose dependencies are done and whose files do not overlap run in parallel. Each task works in its own temporary worktree that holds the current candidate, in a fresh session with one task card and its scoped context. The runner charges and verifies every task before deciding, rejects a task that changed or deleted a file it does not own, and copies only each task's own changes into the candidate. Files ignored by Git, such as `__pycache__`, are discarded with the temporary worktree and never reach the candidate, so they are neither checked nor applied. QA runs once on the whole change. A failure reopens only the tasks behind the failed criteria. A failed command, or a report that does not map cleanly to criteria, adds one fix task over the plan's files, or reopens every planned task when that fix task would not fit one context.
- Dev alone can edit the candidate. It leaves the index untouched. QA reads the changes and checks each criterion. A command failure overrides a favorable opinion. A stale digest, missing evidence, invalid response or unknown spend stops delivery. Review [the role contracts](BACKEND.md).
- An approved candidate passes a content scan. Delivery opens one partial PR and waits for external DEV automation. The operator confirms the required check and PR evidence, then follows the normal human review process. The runner has no production writer.
- Run independent checks with [the repository commands](../../AGENTS.md). The bootstrap suite covers the runner and Issue policy. Add application lint, typing, contract, integration and browser checks before enabling application tasks.

## Specification, technical plan and tasks

The private run journal keeps three layers. The architect produces the last two in one call.

1. **Specification** (`outputs.pm`). PM describes the overall goal, acceptance checklist, exclusions and constraints. Put shared rules in Constraints and keep the goal understandable without the Issue body. The historical `plan.criteria` field holds the ordered checklist.
2. **Technical plan** (`technical_plan`). The architect explains the design, interfaces, risks and verification strategy outside the JSON block. QA receives the complete review including the block. Keep each PM or architect response within 12,000 characters.
3. **Tasks** (`tasks`). Each card owns files and includes dependencies, at least one criterion number and a nonblank test. Include relevant interface decisions in each affected goal. For example, both the API and UI cards should specify the same request path, response fields and error behavior. The runner checks structure. QA must verify that the implementations agree.

A regular Dev prompt includes the Issue number and title, PM goal, exclusions and constraints, and the exact assigned checks with their original numbers. A task covering check 4 still sees it as 4. A mapped retry adds only its failed findings. A combined `fix-*` task receives the full PM specification. This scopes prompt content only. Repository read access is unchanged. Never publish the private journal as a specification.

## Issue template

Use a labeled task with these headings. Each checkbox should describe an observable outcome.

```md
## Description
Who needs the change and what happened?
## Goal
What will be true after the change?
## Acceptance criteria
- [ ] A duplicate observation does not reopen a handled discussion.
- [ ] A material update reopens it once.
## Out of scope
Link any separately tracked work.
## Constraints
List ownership, allowed files, dependencies and evidence requirements.
```

## Operator guide

After the bootstrap is available on main, use a trusted disposable worker. Configure [identity, scanning and delivery](DELIVERY.md), [the verification image](VERIFIER.md) and [bb role dispatch](BB.md) or [headless access](BACKEND.md). Restrict the state directory and worktrees to the worker using local ACLs. They contain private role summaries. Keep them out of shared artifacts.

The commands below use placeholders. Supply previously approved limits. A live start can spend money and publish a PR. The phone listener creates public Issues. Never put tokens on the command line.

```text
python -m orchestrator start ISSUE --tokens N --usd USD --seconds SECONDS --retries 2
python -m orchestrator trace ISSUE
python -m orchestrator resume ISSUE
python -m orchestrator retire ISSUE PENDING_NODE_ID
python -m orchestrator phone --tokens N --usd USD
python -m orchestrator alert SANITIZED_EXPORT --tokens N --usd USD
```

Use [phone setup](PHONE.md) for authorization, alert inputs and receipt recovery. Start one listener per bot. Limits are per Issue. The graph checks cumulative usage at every handoff. The headless adapter sets a CLI spend limit. bb reports tokens and uses an explicit planning rate for cost estimates. Provider calls can overshoot before reporting usage. Require a provider-side cap before relying on an absolute financial limit. Missing usage halts the run. The default two retries are shared between architecture and QA. The timeout applies separately to each agent and verification command.

## Recovery

1. Read the trace and confirm the worker is stopped. Inspect the Issue, worktree, local history, remote branch, PR, deployment status and any phone receipt privately. Never publish the database.
2. At a completed boundary use `resume`. At `await_dev` it only rechecks the recorded PR head and deployment. An empty preview is pending. A verified preview stops at `await_human`.
3. If a node is pending, reconcile external actions and charges before retiring the exact pending ID. Retirement records unknown usage and a terminal escalation. Never replay a possibly completed write. Finish unresolved work manually on the same branch and PR. If a push succeeded before PR creation, verify the remote SHA and existing PRs before opening the single missing PR.
4. Escalations, clarification, rejection and exhausted budgets require operator review. Preserve the original ledger. Do not delete it to reset limits. A second start on the same Issue is refused.

## Scope of evidence

The [ADR](../adr/0001-managed-graph.md) and [skills register](SKILLS_INVENTORY.md) record the engineering choices. A live phone transcript, trace with actual usage, merged PR, verified DEV URL, monitored incident and measured alert delay remain separate acceptance evidence. No production result or cost per shipped feature can be inferred from the offline trace.
