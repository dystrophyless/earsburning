# EarsBurning

EarsBurning explores how small software teams find public requests for a product like theirs. The Discover hypothesis is that a founder can decide whether to join a discussion faster when the evidence, mandatory fit and original source are together. A founder controls whether and how to respond.

Start with [research synthesis](product/research-synthesis.md), [interview findings](product/cusdev-synthesis.md) and [CEO decisions](product/ceo-review.md). The 15 core interviews establish past behavior. They do not establish willingness to pay. The Starter/Pro pilot measures intent. Keep invitations, clicks, interviews, active users and revenue distinct. Check [V1 requirements work](https://github.com/dystrophyless/earsburning/issues/58) before assuming a feature is in scope.

## Boundaries

- `landing/` contains the earlier experiment. `pilot/` and `infra/pilot/` serve the AWS experiment. Read [pilot operations](infra/pilot.md) before interpreting events. The course owner confirmed on 17 December 2026 that any domain qualifies. Use [earsburning.app](https://earsburning.app). A .kz purchase is unnecessary. TLS, deployment separation and observability still matter.
- `orchestrator/` executes the [managed workflow](agents/PROCESS.md). Python owns routing, retries, accounting and deployment checks. [Role settings](agents/BB.md) and the [feature contract](specs/README.md) define what each model receives. [Delivery](agents/DELIVERY.md) describes the trust boundary. Production release requires human action.
- `dystrophyless` owns agent engineering, delivery automation and the design-system assignment. `xiaodlb` owns validation, acquisition and the V1 PRD. `240103098-code` owns infrastructure, telemetry and load. Check GitHub login, transport and effective Git author independently before publishing. Keep identity operation-scoped.

Read the [handoff](HANDOFF.md) next. Keep private traces, interview identifiers, contacts, credentials and invitation links outside public artifacts.
