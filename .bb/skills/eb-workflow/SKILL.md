---
name: eb-workflow
description: Coordinate an authorized engineering Issue or inspect the managed role policy in bb.
---

1. For a routing question run `python -m orchestrator roles`. For availability in this bb environment run `python -m orchestrator bb-check`. Both avoid model calls. See docs/agents/BB.md.
2. For a new run verify a labeled open Issue, authority to spend and publish, a trusted worker, the target fork and the limits in docs/agents/PROCESS.md. If a branch or PR already exists, continue that work there. Never start a second branch.
3. Use `python -m orchestrator start ISSUE --tokens N --usd USD --seconds SECONDS --retries 2` with the approved values. The dispatcher checks .bb/roles.json. Intake can reject. PM keeps every original criterion. Engineering review can return the plan to PM. Dev implements. Independent checks and a fresh QA thread can return findings to Dev. Only the dispatcher publishes a reviewed candidate.
4. Inspect `python -m orchestrator trace ISSUE`. Stop on missing evidence or drift. Follow the recovery guide for interruptions. Wait for verified DEV and human release approval. Never promote to PROD.
5. Keep incident triage separate. Use only the sanitized export flow in docs/agents/PHONE.md. For ordinary questions, local checks and product discovery skip engineering dispatch.
