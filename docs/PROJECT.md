# earsburning

earsburning explores how small software teams find public requests for a product like theirs. The Discover hypothesis is that a founder can decide whether to join a discussion faster when the evidence, mandatory fit and original source are together. A founder controls whether and how to respond.

Start with [research synthesis](product/research-synthesis.md), [interview findings](product/cusdev-synthesis.md) and [CEO decisions](product/ceo-review.md). The 15 core interviews establish past behavior. They do not establish willingness to pay. The Starter/Pro pilot measures intent. Keep invitations, clicks, interviews, active users and revenue distinct. Check [V1 requirements work](https://github.com/dystrophyless/earsburning/issues/58) before assuming a feature is in scope.

## Boundaries

- `landing/` contains the earlier experiment. `pilot/` and `infra/pilot/` serve the AWS experiment. Read [pilot operations](infra/pilot.md) before interpreting events. The course owner confirmed on 17 December 2026 that any domain qualifies. Use [earsburning.app](https://earsburning.app). A .kz purchase is unnecessary. TLS, deployment separation and observability still matter.
- Managed work runs through [the engineering process](agents/PROCESS.md): the chat session orchestrates Markdown role threads in bb ([ADR 0002](adr/0002-markdown-orchestrator.md), [ADR 0015](adr/0015-remove-deterministic-graph.md)). `orchestrator/` holds standalone role-policy tools (`python -B -m orchestrator roles` and `bb-check`), the CI sandbox verifier and private diagnostics. [Role settings](agents/BB.md) and the [feature contract](specs/README.md) define what each model receives. Production release requires human action. See the [historical note](agents/HISTORY.md) for the removed Python graph.
- Course-deliverable mapping: **orchestrator and agent loop** maps to the chat orchestrator with Markdown role threads ([PROCESS.md](agents/PROCESS.md)); **phone voice/text to development** maps to the bb phone path planned in [#317](https://github.com/dystrophyless/earsburning/issues/317) (not yet available; see [PHONE.md](agents/PHONE.md)); **AI On-Call Responder** maps to the read-only AWS on-call alert Lambda ([oncall.tf](../infra/pilot/oncall.tf)).
- `dystrophyless` owns agent engineering, delivery automation and the design-system assignment. `xiaodlb` owns validation, acquisition and the V1 PRD. `240103098-code` owns infrastructure, telemetry and load. Check GitHub login, transport and effective Git author independently before publishing. Keep identity operation-scoped.

Read the [handoff](HANDOFF.md) next. Keep private traces, interview identifiers, contacts, credentials and invitation links outside public artifacts.
