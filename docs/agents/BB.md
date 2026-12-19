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
[orchestrator/bb.py](../../orchestrator/bb.py) protects the file, so any edit
needs a reviewed change to both files.

| Role | Primary | Fallback | Reasoning |
| --- | --- | --- | --- |
| Intake | Claude Sonnet 5.5 | GPT-6.2 Sol | medium |
| Feature Planner (`pm`) | Claude Opus 5.5 | GPT-6.2 Astra | medium |
| Designer (`designer`) | Claude Opus 5.5 | GPT-6.2 Astra | medium |
| Design Critic (`design_critic`) | GPT-6.3 Astra | Claude Sonnet 5.5 | high |
| Consistency Reviewer | GPT-6.3 Astra | Claude Sonnet 5.5 | medium (fallback: high) |
| Dev | GPT-6.2 Sol | Claude Sonnet 5.5 | high (fallback: medium) |
| QA | GPT-6.3 Astra | Claude Opus 5.5 | medium |
| Incident | Claude Sonnet 5.5 | GPT-6.2 Sol | medium |

Intake judges whether a request is worth building, so it uses a mid-tier
model. On the primary route, a provider other than the PM's reviews the plan.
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

In the legacy Python graph, the runner runs the tests, Ruff and the secret scan
with no model involved, and a failed command fails the candidate whatever the
QA role says. The QA model reviews the diff against every acceptance criterion
and checks security.

```sh
python -B -m orchestrator roles     # validate the policy offline before starting roles
python -B -m orchestrator bb-check  # confirm every model and level in this bb environment
```

## Enforcement

This section and the next two apply to the [legacy Python graph](GRAPH.md). In [the chat process](PROCESS.md) the orchestrator follows the same role policy by instruction.

The dispatcher looks up the checkout in the current project on the current host.
For an unregistered worktree it registers the existing folder with the
`project-checkout` provider and waits for the returned ID to become ready.
It checks the host, project and path before passing the ID to the role.
The registration is user-held. Retire unused registrations in bb after the run.
Ambiguous or unavailable matches stop dispatch. The
child must report the expected checkout and, when selected, environment ID.

When bb omits the model snapshot for Claude Code, the runner checks the local
provider record under `~/.claude/projects` for the accepted session UUID.
The checkout, single request, final answer and model must match. Missing or
conflicting evidence stops the run. Keep these private records outside Git.

Inside bb, the runner dispatches each stage to a new child thread with the
pinned settings. It rejects the result and stops the run if any of the
following is true:

- the policy does not match its pin
- the model or reasoning level is not in the bb catalog
- the child reports different execution options, provider, model or checkout
- the turn does not carry the dispatch's unique marker
- the provider does not report the model it ran, or reports a different one

The dispatcher checks the reasoning level in bb's recorded execution options.
When using a local Codex rollout it also checks the recorded effort.

## Evidence for managed reviews

If bb omits the Codex model snapshot, the dispatcher checks one local rollout in
`$CODEX_HOME/sessions` (default `~/.codex/sessions`). The session ID, single turn,
checkout, model, reasoning level, dispatch input and final answer must agree.
Missing or conflicting evidence stops the run. Attributable usage remains chargeable
even when the verdict is rejected. Keep rollout files outside Git.

Consistency review and QA receive up to 96,000 bytes of source from planned files
in the checkout, including validated candidate changes for QA. Phone reviews also
include the graph journal implementation. The source is untrusted. Reviewers must
report missing evidence when they cannot verify a required behavior.

Each bb Dev receives up to 96,000 bytes of UTF-8 text from its own task files
in the isolated copy. This includes candidate additions on a QA retry.
The runner redacts recognized secrets and marks missing, restricted, linked,
binary or oversized files as omitted. These excerpts are untrusted data.
File ownership and shell restrictions still apply.

Consistency review starts at attempt 1 even after PM retries. Attempt 2
receives the prior blockers. The PM plan may put its UI declaration directly
before or after the optional implementation plan heading.

## Fallback

The choice is deterministic and recorded in the trace as `primary` or
`fallback`:

1. Before each stage, the runner reads `bb pool account list`. A provider is
   available when at least one enabled account has no error, no active hold
   and no rejected limit window, or its rejected windows have already reset.
2. If the pool reports the primary provider unavailable, the stage runs on the
   declared fallback. If the fallback is unavailable as well, the run stops.
   If bb has no pool information or returns malformed data, the primary runs.
   A provider listed in `EB_BB_EXCLUDE_PROVIDERS` (comma-separated, for example
   `codex`) counts as unavailable without a pool lookup. Every role whose
   primary is excluded runs its declared fallback, and a role whose fallback
   is excluded too stops the run.
3. If the primary hits a usage limit during the turn, the runner stops that
   thread, counts its tokens and starts the stage once on the fallback, unless
   the fallback is excluded or the turn used the remaining allowance. A limit
   on the fallback stops the run. There is no further switching. When the
   fallback fails, the trace keeps the measured tokens of both turns and marks
   the rest of the attempt as unknown usage.

The runner never uses a model outside the policy. The graph accepts a result
only when its model, level and route match the primary or the declared
fallback.

Set `EB_BB_USD_PER_MTOK` to a positive planning rate before `start`. bb
reports tokens but no invoice, so the budget uses this rate as an estimate for
fresh input. `EB_BB_USD_PER_MTOK_CACHE_READ`, `EB_BB_USD_PER_MTOK_CACHE_WRITE`
and `EB_BB_USD_PER_MTOK_OUTPUT` set the other token classes and default to the
base rate. Fresh input is the total minus output, cache reads and cache writes,
which matches both Claude and Codex usage. Tokens without a consistent
breakdown cost the highest rate. For failed turns, the trace stores measured
counts in `failed_usage` per attempt. A missing breakdown on one attempt leaves
the other attempts' class rates intact. Usage can still be incomplete.

PM may send plain progress prose before one JSON verdict on a new line. The
dispatcher verifies the original message and parses the complete JSON suffix.
Other roles still require a standalone verdict.

The run state records the rates and exclusions, and each trace event records
its token classes. A resumed run or phone Intake handoff stops when either
differs from the current environment.

Outside bb, the runner uses the [headless backend](BACKEND.md), which runs only
Claude. Each role uses its Claude setting, primary or fallback, and there is no
further fallback.

## Skill discovery

Codex, Pi and ACP providers read the skills in `.agents/skills`. Claude Code
reads `.claude/skills`, so the repository tracks a thin entry there for each
project skill. The entry repeats the skill's name and description and points
to the single copy in `.agents/skills`. `python scripts/setup-skills.py`
rejects an entry that no longer matches its source, and
`python scripts/setup-skills.py --write-claude` regenerates them.

## Scope of live checks

The tests in [test_bb.py](../../orchestrator/test_bb.py) use stubbed bb calls.
`bb-check` reads only the live catalog. A real managed run still depends on
provider quotas. Check `bb pool status` before starting, and keep the
coordinator thin. It dispatches roles and reads their verdicts; it does not
do the role work itself.
