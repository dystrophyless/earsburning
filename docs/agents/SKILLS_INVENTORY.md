# EarsBurning skill inventory

Count each framework once, regardless of entry points. A distinct MCP integration is eligible once. Keep setup checks separate from evidence that a tool improved a deliverable. There is no numerical target. Select only the tool needed for the current task.

## External frameworks and tools

| Integration | Use when | Evidence and limits |
|---|---|---|
| [gstack v1.110.3.0](https://github.com/garrytan/gstack/tree/be20e6f4fc329c3b0be59cb9243e42aad029c3fc) | A product assumption, design or plan needs a focused review | [Demand study](../product/office-hours.md), [scope decisions](https://github.com/dystrophyless/earsburning/pull/32), [design and engineering](https://github.com/dystrophyless/earsburning/pull/33). Four reviews in one framework. |
| [Superpowers 7.1.0](https://github.com/obra/superpowers/tree/v7.1.0/skills) | Developing a change, reproducing a failure, coordinating independent work or verifying a fix | [Bootstrap review](bootstrap-review.md) and [regression tests](../../orchestrator/test_graph.py). Six workflows in one framework. |
| [Serena](MCP.md) | Navigate symbols in a known area | Project activation during #37. Local server discovery checked separately. |
| [Semble](MCP.md) | Locate an implementation from a description | Located the backend for #37. Local server discovery checked separately. |
| [Context7](MCP.md) | Current library behavior is material to the task | Local server discovery only. No documentation query claimed. |

Run [the checkout setup](BB.md) once. The [skill lock](../../scripts/skills-lock.json) and [local guide](LOCAL_SKILLS.md) describe the selected files. The [MCP guide](MCP.md) lists versions, setup and smoke tests. No global skill pack is required. Avoid loading full frameworks into role prompts.

## Project skills

| Skill | Enforced operation | Evidence |
|---|---|---|
| [eb-groom-issue](../../.agents/skills/eb-groom-issue/SKILL.md) | Validate PM output and retain each original checkbox | [Graph](../../orchestrator/graph.py) and [helper tests](../../orchestrator/test_skills.py) |
| [eb-qa-evidence](../../.agents/skills/eb-qa-evidence/SKILL.md) | Check criterion coverage, tested digest and command exits | [Retry trace](offline-trace.json) and [helper tests](../../orchestrator/test_skills.py) |
| [eb-workflow](../../.bb/skills/eb-workflow/SKILL.md) | Coordinate a bb run through the repository dispatcher | [Routing tests](../../orchestrator/test_bb.py) and [scope of live checks](BB.md) |

The two Python validators run even when a client has no skill discovery. The bb skill tells the coordinator when to use the dispatcher. The dispatcher enforces routing and transitions.
