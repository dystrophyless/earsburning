# bb setup and role dispatch

## Checkout setup

Run once per checkout from the repository root, after reviewing a trusted
revision. Requirements: Python 3.11 to 3.13 as `python`, uv, Node 22, npm and
Git. gstack also needs Bun 1.4.2+.

```sh
python scripts/bootstrap.py            # verify, install gstack and MCP, smoke test
python scripts/bootstrap.py --offline  # verify tracked files only, no network
```

Use `--skip-codex` to leave `.codex/config.toml` untouched. Everything installs
into ignored directories inside the checkout. See [MCP](MCP.md) and
[local skills](LOCAL_SKILLS.md).

In [the Markdown process](PROCESS.md), only Dev and the Designer edit files as
child roles. Dev is limited to its task card. The Designer works in the Issue
worktree and is limited to the design files in its [role](team/designer.md).

## Role policy

[.bb/roles.json](../../.bb/roles.json) gives every role a primary model and a
fallback model from the other provider. A SHA-256 pin in
[orchestrator/policy.py](../../orchestrator/policy.py) protects the file, so
any edit needs a reviewed change to both files.

| Role | Primary | Fallback | Reasoning |
| --- | --- | --- | --- |
| Feature Planner (`pm`) | Claude Opus 5.5 | GPT-6.2 Astra | medium |
| Designer (`designer`) | Claude Opus 5.5 | GPT-6.2 Astra | medium |
| Design Critic (`design_critic`) | GPT-6.3 Astra | Claude Sonnet 5.5 | high |
| Consistency Reviewer (`consistency_review`) | GPT-6.3 Astra | Claude Sonnet 5.5 | medium (fallback: high) |
| Dev (`dev`) | GPT-6.2 Sol | Claude Sonnet 5.5 | high (fallback: medium) |
| QA (`qa`) | GPT-6.3 Astra | Claude Opus 5.5 | medium |

On the primary route, a provider other than the PM's reviews the plan.
One planner thread writes the specification, plan and tasks in separate steps.
A fresh session checks engineering feasibility and consistency. A different
model reviews the Dev implementation. The policy check keeps the planner and
reviewer, Designer and Design Critic, and Dev and QA on different models
across every primary and fallback route.

For `UI: required`, the [design step](PROCESS.md#design-step) starts after
specification approval and Issue worktree creation. The Designer works there
and a fresh read-only Design Critic reviews the result. The orchestrator
commits the design after explicit owner approval and sends the Issue worktree
paths in every plan, tasks and revise message.

```sh
python -B -m orchestrator roles     # validate the policy offline before starting roles
python -B -m orchestrator bb-check  # confirm every model and level in this bb environment
```

## Fallback

In [the chat process](PROCESS.md), check `bb pool status` before starting
roles. If a role's primary provider is unavailable, switch only to the role's
declared fallback in `.bb/roles.json`, and record the fallback in the PR body.
Never run a role in the orchestrator session or with project defaults. When no
allowed model is available, stop and tell the owner.

## Skill discovery

Codex, Pi and ACP providers read the skills in `.agents/skills`. Claude Code
reads `.claude/skills`, so the repository tracks a thin entry there for each
project skill. The entry repeats the skill's name and description and points
to the single copy in `.agents/skills`. `python scripts/setup-skills.py`
rejects an entry that no longer matches its source, and
`python scripts/setup-skills.py --write-claude` regenerates them.

## Scope of live checks

The tests in [test_policy_tool.py](../../orchestrator/test_policy_tool.py) use
stubbed bb calls. `bb-check` reads only the live catalog. A real managed run
still depends on provider quotas. Check `bb pool status` before starting, and
keep the coordinator thin. It dispatches roles and reads their replies; it does
not do the role work itself.
