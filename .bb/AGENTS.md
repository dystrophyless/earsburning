# earsburning in bb

Follow the root AGENTS.md Issue and review rules.

A chat session that receives an owner's feature or change request is the orchestrator. Follow docs/agents/PROCESS.md and the eb-workflow skill (.bb/skills/eb-workflow/SKILL.md). Start every role as a child thread with the provider, model and reasoning level from .bb/roles.json. Switch only to a role's declared fallback when its provider is unavailable. Never run a role in your own session or with project defaults. Answer questions and inspect status directly without starting roles.

A child thread whose first message names a role file reads docs/agents/team/<role>.md and performs only that role. It never spawns threads, commits, pushes or contacts GitHub. Only Dev and the Designer edit files in the Issue worktree. Dev edits only its task card's files. The Designer edits only the design files listed in docs/agents/team/designer.md.

Runs on the legacy Python graph (docs/agents/GRAPH.md) keep its dispatcher rules: in a managed child, return the JSON verdict the runner expects.
