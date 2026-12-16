# Engineering review · Whole EarsBurning product (Part 1.2)

**16 December 2026 · Independent staff engineering review · gstack `/plan-eng-review`**

## Review record

| Item | Value |
|---|---|
| Issue | #30 · Part 1.2 |
| Target | The whole product plan: `docs/product/ceo-review.md` at `15a1dec` (#29: D1–D13, scope S1–S10) plus D14–D14.9 and DR45 in `docs/product/landing-plan.md` (#31) |
| Replaces | The landing-only engineering review previously on this branch (`8b83cc5`) |
| Method | gstack `/plan-eng-review` sections: Scope Challenge, Architecture (two shapes, eight red flags), Code quality, Tests, Performance, failure modes |
| Who | Run by an independent Codex `gpt-6.3-astra` high agent (bb thread `thr_tugdnyidy8`) and checked by Claude. The owner delegated engineering decisions to agreement between the two. Agreed: E1–E4 and E6–E23. **E5 (initial conversation source) is not agreed** and is left to the owner (see below). |
| Limits | Nothing was executed: no application, deployment, integration, load or user result is verified. |

## Owner decisions taken during this review (16 Dec 2026)

- **Order of work:** Part 1.4 (the smoke-test landing, #31 and #35) first, then Part 1.5, then the application build. No application code is written under this review.
- **Application ownership:** the Full-Stack & API role belongs to a fourth team member. Their GitHub login is still to be recorded.
- **Spending now:** only the domain and hosting. Domain `earsburning.app` (free through the owner's GitHub Student Developer Pack at name.com); the instructor allowed any domain instead of `.kz`. Hosting on AWS, as the course names. AI, identity and other paid services are not approved yet.
- **Conversation source for the application: open.** Direct competitors rely on Reddit (Bazzly, RedShip, Reppit, ReddLeads, Mention Drop; #21), and SubSignal shut down after losing Reddit API access (#23). Options recorded for the owner: Stack Exchange API with attribution plus founder-supplied links (Claude's recommendation), a read-only GitHub App plus links (the engineering reviewer's proposal), founder-supplied links only, or Reddit under a commercial agreement.

---

| Area | Verdict |
|---|---|
| Product direction | **Proceed with a narrower Discover V1** |
| Architecture | Approve with the changes below |
| Live conversation discovery | **Blocked pending source clearance** |
| Live Post reply | **Blocked pending D13 implementation and verification** |
| Priced smoke test | Proceed with corrected measurement and hosting approval |
| Complete course submission by 17 December | **Not realistically achievable from the reviewed baseline** |
| Recommended delivery | One stateful Discover workflow, deployed and demonstrable, with honest evidence of everything else |

The most valuable engineering investment is the ability to remember what happened in a conversation, compare its requirements against product evidence, and bring it back when something important changes.

That is the feature I would demonstrate at the defense. It survives an LLM outage, does not require automatic posting, and directly addresses the strongest interview findings.

The largest engineering risks are source access, irreversible publishing, measurement integrity and the amount of mandatory engineering infrastructure still outstanding.

---

## Review basis

I reviewed the supplied Git references directly, independently of the checked-out branch.

| Document | Reviewed revision |
|---|---|
| CEO review, D1–D13 | `15a1dec` |
| Landing plan, D14–D14.9 and DR1–DR48 | `origin/issue-31/discover-landing` at `a046b67` |
| Source access and reply restrictions | `origin/issue-23/source-access` at `f7aa4e4` |
| Office Hours, CusDev synthesis and pricing | `origin/main` at `3377b06` |
| Research synthesis and pilot protocol | `84dffeb0` |
| Stateful replay and draft comparison | `afd326da` |
| Superseded engineering review | `origin/issue-30/landing-reviews` |
| Binding course requirements | `final-project-requirements.md` |

I also inspected the existing landing implementation, its browser checks, the repository tree, contribution rules and the requested engineering-review methodology.

All findings below are review findings and proposed decisions. No application, deployment, external integration, performance result or user behavior was verified through execution. No files were changed, accounts created, paid APIs called or messages sent.

# Scope Challenge

## 0.1 What already exists

The research provides considerably more reusable material than the application architecture.

| Existing asset | Engineering use |
|---|---|
| 15 core customer interviews | Acceptance criteria and product boundaries |
| 22 frozen conversation requests and 44 decisions | Regression fixtures and evaluation dataset |
| Product evidence codes P1–P4 and R1–R7 | Initial evidence model |
| Nine short cues and corresponding drafts | Baseline for draft-quality evaluation |
| Six replay branches | Independent state-machine test cases |
| Source-access research | Initial provider capability matrix |
| Pricing workbook and sensitivity studies | Cost-budget model |
| Landing prototype and Playwright checks | Starting point for public presentation |
| GitHub Issue workflow | Mandatory contribution and traceability gate |

`origin/main` contains research, documentation and repository workflow tooling. I found no production application, application dependency manifest, database migrations, OpenAPI contract, deployment infrastructure or application test suite in that tree.

The earlier engineering review explicitly addressed a local deterministic example. Its conclusion about having no unmitigated critical failures applies to that limited scope only.

[CRITICAL] (confidence: 10/10) docs/product/eng-review.md:93 — The earlier review cannot establish readiness for a multi-tenant application, source integrations, AI generation or public posting.

[CRITICAL] (confidence: 10/10) docs/product/ceo-review.md:155 — The accepted deadline deliverables exclude most of the implementation required by Parts 2 and 3 of the course.

## 0.2 Challenge the premises

| Premise | Evidence | Engineering conclusion |
|---|---|---|
| Founders experience noise and mismatches | Concrete interview examples | Supported |
| Founders want a paid Discover product | 0/15 reported dedicated search expenditure | Unverified |
| Discover improves ordinary search | Ask HN comparison produced 1/100 against 8/100 | Existing ranking failed |
| Historical state improves decisions | Identical day-four inputs require opposite outcomes | Supported by synthetic examples |
| AI-generated replies add value | Nine short cues contained most decision information | Unverified |
| Relevant conversations are commercially accessible | No source cleared | Unverified |
| In-app publishing is broadly available | Platform-specific restrictions | Contradicted as a general assumption |
| Monitor and Showcase have independent paid demand | Interview behavior and vendor evidence only | Unverified |

Sources include `cusdev-synthesis.md:13–26,50–66`, `ceo-review.md:75–86`, `source-access/README.md:11–28` and `kill-the-prompt/replay.md:3–18`.

**Four commercially important premises remain unverified.** The implementation should expose measurements that can resolve them.

A particularly important result is that the replay can also be implemented with a spreadsheet or scheduled assistant. The product must demonstrate a measurable improvement in attention, timeliness or effort.

## 0.3 Minimum credible product

I recommend the following V1 boundary.

### Build

1. Founder authentication.
2. One product with structured, evidence-backed product facts.
3. Authorized conversation intake.
4. Persistent conversation history.
5. Deterministic requirement matching.
6. A bounded review queue.
7. Manual review decisions and outcome recording.
8. Material-change detection and one-time resurfacing.
9. An editable composer with optional, explicitly requested AI assistance.
10. Source availability, freshness and operational visibility.

### Design now, enable later

- Live ingestion from approved social platforms.
- Live Post reply.
- Monitor notifications.
- Showcase publication and withdrawal.
- Shared team queues and assignments.
- Multi-product reporting.
- Billing and subscription management.

The proposed scope preserves D1–D13, with one explicit amendment required. The team must authorize building the application and approved integrations earlier than the CEO plan originally contemplated.

## 0.4 Complexity and structural challenge

These are planning estimates, excluding generated clients, vendored dependencies and generated infrastructure artifacts.

| Arrangement | Estimated authored files | Independently deployed application processes | Assessment |
|---|---:|---:|---|
| Separate services for ingestion, matching, drafting, publishing, notifications, billing and modules | 150–250 | 7–10 | Excessive coordination and operational overhead |
| Modular monolith with API and worker | 65–110 | 2 | Recommended V1 |
| Deadline demonstration with persistent core and limited integrations | 30–55 | 1–2 | Potentially deliverable with parallel ownership |

The course infrastructure and engineering-agent harness add substantial work beyond these counts.

**Decision:** use a modular monolith with clear internal ownership, one database and two execution roles. Keep the engineering orchestrator separately isolated.

## 0.5 Search check

I checked the following established mechanisms against their current documentation.

| Problem | Recommended mechanism | Reason |
|---|---|---|
| Concurrent job claiming | [PostgreSQL `SKIP LOCKED`](https://www.postgresql.org/docs/current/sql-select.html) | Appropriate for queue consumers with bounded transactions |
| Duplicate active records | [PostgreSQL partial unique indexes](https://www.postgresql.org/docs/current/indexes-partial.html) | Enforce business invariants in the database |
| Database connections | [PgBouncer transaction pooling](https://www.pgbouncer.org/features.html) | Bound database connections independently of web replicas |
| Queue delivery and recovery | [Redis Streams consumer groups](https://redis.io/docs/latest/develop/data-types/streams/) | Pending deliveries and acknowledgements are available |
| Scheduled execution | [Kubernetes Jobs](https://kubernetes.io/docs/concepts/workloads/controllers/job/) | Duplicate execution remains possible, requiring idempotent handlers |
| Distributed tracing | [OpenTelemetry context propagation](https://opentelemetry.io/docs/concepts/context-propagation/) | Correlate application, database, worker and provider operations |
| Browser simulation | [Grafana k6/browser](https://grafana.com/docs/k6/latest/using-k6-browser/) | Supports real Chromium interaction alongside protocol workloads |

These are **Layer 1** choices using established capabilities. The product-specific matching and resurfacing rules are **Layer 2** work.

There is no compelling reason to build a custom message broker, distributed locking service, workflow language, search engine or vector database for Discover V1.

## 0.6 Distribution

Deliver a responsive web application. There is no current justification for a native mobile app, browser extension or downloadable desktop client.

Use one immutable Linux application image with separate API and worker entrypoints, a frontend artifact, and versioned deployment manifests. Build for the selected cluster architecture.

The public landing, authenticated application and development environment need independent release and measurement boundaries.

---

# Section 1 — Architecture review

## 1.1 Two shapes before one

### Shape A — Application-owned state

```text
Browser
   |
Application API
   |
Discover domain
   |
PostgreSQL
   |
Outbox -> Redis -> Worker -> External providers
```

The application owns conversation state and business decisions. Workers obtain external information and submit domain events.

### Shape B — Provider-owned state

```text
Browser -> Backend aggregator
                 |
         Source APIs + LLM
                 |
         Cached search results
                 |
         Client-side review state
```

The application reconstructs the queue from current external results and previously cached data.

| Property | Shape A | Shape B |
|---|---|---|
| Reproduce historical decisions | Strong | Weak |
| Preserve founder decisions | Straightforward | Requires additional persistence |
| Operate during source outages | Yes, with visible freshness | Limited |
| Prevent repeat notifications | Database invariant | Difficult |
| Provider dependency | Isolated | Present on normal reads |
| Initial implementation | Moderate | Smaller |
| Long-term complexity | Lower | Higher |

**Pick Shape A.**

A founder should be able to open the queue without contacting a social platform or language model. One domain operation should decide what a conversation means, whether it belongs in the queue and whether it deserves another review.

This is a deeper and safer interface than exposing the stages of fetching, classifying, ranking, filtering and notifying to independent callers.

## 1.2 Recommended stack

| Component | Recommendation |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI, Pydantic |
| API contract | OpenAPI 3.1, contract-first |
| Database | PostgreSQL, SQLAlchemy, Alembic |
| Pooling | PgBouncer |
| Background processing | Redis-backed worker with a PostgreSQL outbox |
| Application authentication | Managed identity provider with server-validated identity |
| Observability | OpenTelemetry Collector, Prometheus, Grafana, Loki, Tempo |
| Packaging | Docker, immutable image digests |
| Deployment | Kubernetes with Helm or Kustomize |
| Infrastructure | OpenTofu or Terraform |
| Testing | pytest, generated contract validation, Playwright, k6 |
| Delivery automation | GitHub Actions plus a persisted agent execution graph |

These are proposed technology choices. The reviewed repository does not establish an existing application stack that must be preserved.

## 1.3 Full application architecture

```text
                            INTERNET
                               |
                        DNS / HTTPS / WAF
                               |
                        Kubernetes ingress
                         /       |       \
                        /        |        \
                  Landing     Web app     API
                     |           |         |
                     |           +---------+
                     |                     |
              Experiment events      Authentication
                     |                     |
                     |             Application services
                     |             ┌──────────────────┐
                     |             │ Products & facts │
                     |             │ Discover         │
                     |             │ Composer         │
                     |             │ Source policy    │
                     |             │ Monitor  [later] │
                     |             │ Showcase [later] │
                     |             └────────┬─────────┘
                     |                      |
                     +------- PgBouncer ----+
                                  |
                              PostgreSQL
                           /      |       \
                    Decisions   Outbox   Audit
                                   |
                                  Redis
                                   |
                                Worker
                        /          |          \
                 Source reads   Recheck     Removal
                 and polling    changes     and expiry
                        |
                 Approved providers

    Explicit Generate ──> Draft gateway ──> LLM ──> Fact validator
    Explicit Post ──────> Publishing gateway ─────> Approved source

    All services ───────> OTel Collector ──> Metrics / logs / traces
                                                    |
                                             Phone alerts
                                                    |
                                         Read-only AI responder
```

The engineering orchestrator has its own deployment, permissions and state. It does not share the application's source publishing credentials.

### Important boundary

The worker may:

- Read authorized sources.
- Recheck conversations.
- Recalculate product fit.
- Detect meaningful changes.
- Update queue visibility.
- Perform permitted deletion and retention work.

The worker must never independently generate a reply or publish one.

That distinction enforces D7 and D13 structurally.

## 1.4 Data model

Use UUIDs, UTC timestamps, foreign keys, explicit uniqueness constraints and optimistic concurrency versions.

Every customer-owned resource must have an enforceable workspace ownership boundary.

| Table | Key fields and responsibility |
|---|---|
| `users` | `id`, `identity_provider`, `provider_subject`, `created_at`, `disabled_at` |
| `workspaces` | `id`, `name`, `owner_id`, `created_at` |
| `memberships` | `workspace_id`, `user_id`, `role`, unique membership |
| `products` | `id`, `workspace_id`, `name`, `description`, `facts_version`, `active` |
| `product_facts` | `id`, `product_id`, `code`, `attribute`, `value`, `evidence_url`, `verified_at`, `valid_until`, `version` |
| `source_connections` | `id`, `workspace_id`, `provider`, `external_account_id`, `credential_ref`, `scopes`, `status`, `last_success_at` |
| `source_policies` | `provider`, `policy_version`, permitted operations, retention rules, review date, approval reference |
| `source_syncs` | `connection_id`, `query_key`, `cursor`, `next_poll_at`, `failure_count`, `gap_since`, `budget_remaining` |
| `threads` | `id`, `workspace_id`, `source`, `external_id`, `canonical_url`, `availability`, `last_checked_at`, `deleted_at` |
| `thread_aliases` | `thread_id`, `source`, `external_id`, `merge_basis` |
| `thread_events` | `id`, `thread_id`, `external_event_id`, `event_type`, `occurred_at`, `observed_at`, permitted payload, `content_hash` |
| `opportunities` | `id`, `product_id`, `thread_id`, `state`, `decision_reason`, `brand_named`, `material_version`, `version` |
| `requirement_checks` | `opportunity_id`, `requirement`, `result`, `fact_id`, `facts_version`, `reason` |
| `review_states` | `opportunity_id`, `user_id`, `last_seen_version`, `last_reviewed_version`, `label`, `reviewed_at` |
| `resurface_events` | `opportunity_id`, `material_version`, `reason`, `created_at`, `acknowledged_at` |
| `drafts` | `id`, `opportunity_id`, `user_id`, encrypted text, `revision`, `updated_at`, `expires_at` |
| `generation_runs` | `id`, `draft_id`, `input_version`, `model`, `prompt_version`, `evidence_ids`, `status`, token counts, cost |
| `publication_attempts` | `id`, `opportunity_id`, `connection_id`, `target_id`, `text_hash`, `idempotency_key`, `status`, `external_reply_id`, `result_url` |
| `outcomes` | `opportunity_id`, `outcome_type`, `evidence_basis`, `recorded_at` |
| `outbox` | `id`, `event_type`, `aggregate_id`, `dedupe_key`, `available_at`, `published_at` |
| `webhook_receipts` | `provider`, `delivery_id`, `received_at`, `processing_status` |
| `audit_events` | Actor, action, resource, result, reason, timestamp, trace ID |
| `experiment_visitors` | Experiment, pseudonymous participant key, cohort, recruitment classification |
| `experiment_events` | Visitor key, event type, tier, event time, unique request identifier |

The deadline implementation can combine related tables where this does not weaken a business invariant.

### Required database invariants

```text
UNIQUE (workspace_id, source, external_id)
UNIQUE (product_id, thread_id)
UNIQUE (thread_id, external_event_id)
UNIQUE (opportunity_id, material_version)   -- resurfacing
UNIQUE (provider, delivery_id)              -- webhook receipt
UNIQUE (workspace_id, idempotency_key)      -- publication request
```

Use an additional partial uniqueness constraint to prevent concurrent unresolved publication attempts for the same account, target and text.

[CRITICAL] (confidence: 9/10) docs/product/ceo-review.md:250 — A canonical thread key is identified as settled, but the plan does not specify its uniqueness, aliasing or collision behavior.

Use the provider's stable identifiers when available. Preserve original URLs separately. Merge cross-posts only when sufficient evidence connects the same author and request. Ambiguous matches require review.

Two similar questions posted by different buyers must remain distinct.

## 1.5 Discover processing and change detection

### Intake

The first usable application should accept:

- A permitted founder-supplied reference.
- A structured founder-supplied description where processing rights exist.
- Events from an explicitly approved source connector.
- Clearly labelled synthetic fixtures in development and demonstrations.

A pasted URL grants no automatic right to fetch its content. Do not implement unrestricted server-side URL retrieval.

### Fit evaluation

For each mandatory requirement, return one of:

| Result | Meaning |
|---|---|
| `supported` | A current verified product fact supports the requirement |
| `unsupported` | A verified product fact conflicts with it |
| `unknown` | Evidence is missing, incomplete or expired |
| `not_applicable` | The requirement does not apply to this product |

A mandatory mismatch suppresses a promotional suggestion.

An unknown must remain visible. A missing budget cannot be turned into evidence of affordability.

The product should distinguish between:

- An open request.
- Troubleshooting.
- A decision already made.
- A brand mention.
- An unrelated discussion.
- An unavailable conversation.

A generic relevance score adds little value here. The founder needs the reason.

### Reconciliation and resurfacing

```text
                         New observation
                               |
                  Is processing authorized?
                      /                   \
                    No                     Yes
                    |                       |
               Discard / gap         Resolve identity
                                             |
                                     Existing event?
                                       /         \
                                     Yes          No
                                      |            |
                                   Ignore     Apply event
                                                   |
                                    Recompute material facts
                                                   |
                              +--------------------+------------------+
                              |                    |                  |
                         Unavailable          No material       Material
                         or disallowed           change           change
                              |                    |                  |
                          Suppress              No action       Evaluate state
                                                                      |
                                                     +----------------+-----------+
                                                     |                            |
                                              Choice closed                Open and useful
                                                     |                            |
                                              Close quietly              Resurface once
```

**Proposed material changes**

- The buyer supplies a previously missing mandatory requirement.
- Budget or volume becomes known.
- A verified product capability changes the fit.
- The buyer explicitly reopens the choice.
- A new question requires action.

**Non-material changes**

- Another retrieval of the same URL.
- A repost without new information.
- Likes, formatting changes or popularity changes.
- A duplicate webhook.
- An unchanged record returned by another polling cycle.

The application increments `material_version` only when the meaning relevant to the decision changes.

A unique resurfacing record guarantees one queue return per material version.

[CRITICAL] (confidence: 10/10) docs/product/ceo-review.md:490 — The transition from `CLOSED_*` to `REVIEW` is too broad. It permits a deleted or permanently unavailable conversation to return after an unrelated material change.

Replace that transition with explicit rules.

```text
WAITING      + buyer confirms requirements  -> REVIEW_ONCE
CHOSEN_OTHER + duplicate                    -> remain closed
CHOSEN_OTHER + explicit reopening           -> REVIEW_ONCE
LOCKED       + unrelated edit               -> remain unavailable
DELETED      + stale delivery               -> remain deleted
HANDLED      + new actionable question      -> REVIEW_ONCE
```

The day-four example is an evaluation fixture. Production behavior should be event-driven rather than waiting four calendar days.

## 1.6 Background jobs

| Job | Trigger | Important guarantee |
|---|---|---|
| Source poll | Configurable schedule | Only approved sources within quota |
| Webhook processing | Verified provider event | Durable deduplication |
| Conversation reconciliation | New observation | Ignore duplicates and stale events |
| Fit recalculation | Product facts changed | Preserve the previous decision history |
| Resurface | Material change | One visible return per material version |
| Availability refresh | Scheduled or before action | Preserve last successful check |
| Source revocation | Provider or policy change | Disable affected operations immediately |
| Content removal | Deletion event or reconciliation | Purge prohibited content and derivatives |
| Retention cleanup | Scheduled | Expire drafts and temporary data |
| Outbox recovery | Scheduled and continuous | Recover unpublished jobs following crashes |

Use bounded exponential backoff with jitter, per-provider concurrency limits, dead-letter handling and a visible backlog age.

A Redis outage must not erase an accepted review decision. Persist the state transition and outbox entry in one PostgreSQL transaction. Rebuild pending queue delivery from that durable record.

## 1.7 OpenAPI 3.1 surface

The authoritative contract should be:

```text
docs/specs/
  PRD.md
  ARCHITECTURE.md
  DATA_MODEL.md
  ACCEPTANCE_CRITERIA.md
  openapi.yaml

docs/adr/
  0001-modular-monolith.md
  0002-source-permissions.md
  0003-conversation-state.md
  0004-publication-safety.md
  0005-experiment-measurement.md
```

Generate the TypeScript client and request/response validators from the contract. Validate the server against the same contract in CI.

A framework-generated specification that silently replaces the authored contract would violate the intended source-of-truth requirement.

### Application resources

| Method | Resource | Purpose |
|---|---|---|
| `GET` | `/v1/me` | Current identity and memberships |
| `GET, POST` | `/v1/products` | List and create products |
| `GET, PATCH` | `/v1/products/{id}` | Product configuration |
| `GET, POST` | `/v1/products/{id}/facts` | Verified product evidence |
| `PATCH, DELETE` | `/v1/facts/{id}` | Update or retire evidence |
| `GET` | `/v1/source-capabilities` | Current permitted operations |
| `GET, POST` | `/v1/connections` | Approved source connections |
| `DELETE` | `/v1/connections/{id}` | Disconnect and initiate cleanup |
| `GET` | `/v1/connections/{id}/status` | Freshness, gaps and limitations |
| `POST` | `/v1/products/{id}/references` | Submit an authorized conversation |
| `GET` | `/v1/products/{id}/opportunities` | Cursor-paginated queue |
| `GET` | `/v1/opportunities/{id}` | Card, evidence, changes and allowed actions |
| `GET` | `/v1/opportunities/{id}/history` | Permitted event history |
| `PUT` | `/v1/opportunities/{id}/review` | Record a founder decision |
| `PUT` | `/v1/opportunities/{id}/seen` | Acknowledge the displayed version |
| `GET, PUT` | `/v1/opportunities/{id}/draft` | Read and save the founder's draft |
| `POST` | `/v1/opportunities/{id}/generations` | Explicit draft generation |
| `GET` | `/v1/generations/{id}` | Generation result or failure |
| `POST` | `/v1/opportunities/{id}/publications` | Explicit, authorized publishing |
| `GET` | `/v1/publications/{id}` | Publication status and reconciliation |
| `POST` | `/v1/opportunities/{id}/outcomes` | Record supported outcomes |
| `POST` | `/v1/webhooks/{provider}` | Authenticated provider webhook |
| `DELETE` | `/v1/me/data` | Initiate account-data removal |

The publication endpoint should remain unavailable until a source is cleared.

### Future resources

```text
GET  /v1/products/{id}/mentions
PUT  /v1/mentions/{id}/review

POST /v1/testimonials
POST /v1/testimonials/{id}/permissions
POST /v1/testimonials/{id}/placements
POST /v1/permissions/{id}/withdrawals
GET  /v1/public/placements/{id}
```

Do not advertise unimplemented operations in the deployed production contract as available endpoints.

### API conventions

- Cursor pagination with a maximum page size.
- Stable machine-readable error codes.
- `401` for missing or invalid identity.
- `403` for forbidden operations.
- `409` or `412` for conflicting state or revisions.
- `422` for invalid business input.
- `429` with retry guidance for exhausted limits.
- `503` for unavailable dependencies.
- Idempotency keys for operations with external effects.
- Revision preconditions for mutable drafts and decisions.
- No credentials, provider tokens or raw provider errors in responses.

## 1.8 LLM use and internal fact checking

[CRITICAL] (confidence: 10/10) docs/product/ceo-review.md:320 — The internal fact check is a policy promise without a mechanism that prevents unsupported claims from reaching the generated draft.

A second unrestricted LLM call is insufficient as the only fact checker.

I recommend constrained generation.

```text
Generate reply pressed
          |
          v
Check source-processing permission
          |
Check product facts and current card version
          |
Construct minimal approved context
          |
Request structured generation
          |
Validate schema and evidence references
          |
Render factual clauses from verified product facts
          |
Reject forbidden URLs, unsupported claims and stale facts
          |
Offer draft in editor
```

The model should return a constrained reply plan containing fields such as:

```json
{
  "intent": "clarify_requirement",
  "fact_codes": ["P1", "P2"],
  "question_code": "weekly_volume",
  "include_affiliation": true
}
```

The application renders factual statements from verified data and approved language. A model may select the appropriate fact and question. It cannot invent a price, feature, customer outcome or URL.

For V1, keep the editable output short and use no automatically inserted testimonials.

### Editor guarantees

1. Generation starts only following an explicit press.
2. The existing draft remains editable during generation.
3. A response must match the original draft revision and evidence version.
4. A changed draft requires an inline replacement choice.
5. A timeout, refusal or invalid response leaves existing text intact.
6. Instructions inside source text cannot change system permissions.
7. The generation endpoint has no publishing capability.
8. Founder-written claims remain the founder's responsibility.

**Proposed resolution of the composer gaps:** retain authenticated application drafts per user and conversation, with encryption, revision checking and a defined expiry. Update the status line independently of the editor.

The public landing retains DR11's in-memory-only behavior.

## 1.9 Post reply — D13 implementation

Publishing is the highest-risk product operation.

[CRITICAL] (confidence: 10/10) docs/product/ceo-review.md:487 — The state machine represents publication as success or failure but omits an uncertain outcome after a network timeout.

A provider may accept a post before the application loses the response. Retrying can create a duplicate public comment.

### Required publishing state machine

```text
EDITING
   |
   | explicit Post reply
   v
VALIDATING
   |
   +--- disallowed / stale / expired ---> BLOCKED
   |
   v
SENDING
   |
   +--- confirmed success -------------> POSTED
   |
   +--- confirmed rejection -----------> FAILED
   |
   +--- uncertain outcome -------------> UNKNOWN
                                            |
                                 Read-only reconciliation
                                     /               \
                              Found reply       Still uncertain
                                  |                    |
                               POSTED           Block repeat send
```

There is no scheduled publishing queue.

The publication gateway must verify the authenticated user, workspace, source account, target, current text, current thread eligibility, provider permissions and emergency switch immediately before submission.

The application cannot promise exactly-once public posting through a provider that offers neither idempotency nor reliable reconciliation.

### D13 acceptance matrix

| Rule | Implementation | Required test |
|---|---|---|
| 1. Discover exclusion | Exclude known-uncommentable threads before queue delivery | Locked and deleted disappear, unknown stays unconfirmed |
| 2. Monitor view-only | Separate visibility from reply eligibility | Viewable locked mention remains readable |
| 3. Inline preview | Display exact account, discussion and current text | Change account or text and verify target binding |
| 4. Explicit press | Only the authenticated publication request may send | Polling, generation and opening a card produce zero writes |
| 5. Preserve text | Persist draft independently of publishing | Revoked token, rejection and timeout preserve text |
| 6. Duplicate protection | Idempotency and unresolved-attempt constraints | Concurrent presses, retries and uncertain outcomes |
| 7. Visible result | Show confirmed link, reason or uncertain status | Exercise all three result classes |
| 8. Disable forbidden sending | Enforce permission at UI and server | Direct forbidden API request produces zero provider calls |
| 9. Emergency switch | Authoritative server-side per-platform switch | Switch activated between review and dispatch prevents sending |
| 10. Verification | Dedicated automated coverage for rules 1–9 | Missing safeguard coverage fails CI |

Changing the switch cannot retract a request already accepted by an external provider. The interface and runbook must acknowledge that limitation.

## 1.10 Monitor and Showcase

### Monitor — Stage 2

Reuse source observations, product identity and the conversation history.

Add a separate mention classification and review state.

```text
Conversation
   |
   +--- Open choice request --> Discover
   |
   +--- Brand mention --------> Monitor
   |
   +--- Both -----------------> Both views, one conversation
```

A closed discussion may still be a valuable mention. Discover exclusion must never delete Monitor's permitted view.

Track tags, untagged recommendations and requests separately. Compare delivery against existing native notifications.

### Showcase — Stage 3

Showcase requires its own authorization model.

```text
testimonial
  ├── exact quote
  ├── approved byline
  ├── approved destination
  ├── consent evidence
  ├── approval status
  ├── placement records
  └── withdrawal history
```

A testimonial may have an optional reference to a conversation. It must also support direct customer-supplied evidence.

[CRITICAL] (confidence: 9/10) docs/product/ceo-review.md:287 — A shared canonical conversation alone cannot serve as a Showcase consent record because permission belongs to the exact quote, attribution and destination.

Withdrawal must immediately disable controlled publication, invalidate caches and record outstanding removal work.

A website permission cannot authorize a social reply. A presentation permission cannot authorize an embed.

## 1.11 External integrations

The course requires three real, non-trivial product integrations. It does not specifically require payment integration or social-network publishing.

My recommended combination is managed identity, an authorized conversation source and requested language-model generation.

Telegram serves the separate engineering delivery requirement.

### Integration 1 — Google Cloud Identity Platform

**Purpose:** authentication, session lifecycle, identity verification and account protection.

The application needs persistent founder identity to protect private product information, drafts and review history.

**Current commercial conditions**

- Tier 1 providers include social sign-in.
- The published free allowance covers the first 50,000 monthly active users.
- The next tier is $0.0055 per monthly active user.
- Without a billing instrument, the published Tier 1 daily limit is 3,000 active users.
- Standard account creation has a limit of 100 accounts per IP per hour.

Sources: [Identity Platform pricing](https://cloud.google.com/identity-platform/pricing), [quotas and limits](https://docs.cloud.google.com/identity-platform/quotas), [service terms](https://cloud.google.com/terms/service-terms).

**Failure behavior**

- Invalid identity → reject.
- Provider outage → preserve eligible existing sessions according to their expiry policy.
- Revoked account → prevent protected operations.
- New login unavailable → explain the outage without creating an anonymous authenticated account.

Verify token signatures, issuer, audience and expiry. Revocation requires its own handling, as documented in [Firebase token verification](https://firebase.google.com/docs/auth/admin/verify-id-tokens).

**Owner decision:** cloud project registration, identity configuration, data-processing review and billing limits.

### Integration 2 — GitHub App for explicitly authorized conversations

**Purpose:** a genuine, permissioned conversation integration for software founders.

A founder can install a read-only GitHub App on selected repositories. EarsBurning can ingest eligible Issues and comments, observe changes and demonstrate persistent decisions.

This is a proposed addition to the CEO plan. Authorization to implement it has not been granted.

It supplies an engineering path for source integration without relying on an unapproved Reddit deployment. It does not establish that GitHub contains sufficient acquisition opportunities.

**Current commercial conditions**

- GitHub Free has a published $0 plan.
- GitHub App installations have a minimum authenticated REST allowance of 5,000 requests per hour.
- Higher-throughput and resale use can require additional arrangements.
- GitHub prohibits abusive access and API-based spam.

Sources: [GitHub pricing](https://github.com/pricing), [REST rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api), [GitHub API terms](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service).

**Engineering requirements**

- Repository allowlist and least-privilege installation.
- Read-only Issues permission.
- Verify webhook signatures against the original request bytes.
- Deduplicate delivery identifiers.
- Periodically reconcile missed events.
- Exclude pull requests returned by Issues endpoints.
- Remove access on installation revocation.
- Never download unrelated repositories for prospecting.

Sources: [GitHub webhook validation](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries), [Issues API](https://docs.github.com/en/rest/issues/issues).

**Failure behavior:** show the last successful synchronization and coverage gap. Continue accepting permitted founder-supplied references.

**Owner decision:** register a GitHub App, approve selected repositories, establish permitted processing and confirm that this narrower source is acceptable for the course.

If this source lacks relevance to actual founders, retain it as engineering integration evidence and avoid representing it as validated Discover coverage.

### Integration 3 — OpenAI API

**Purpose:** explicitly requested draft assistance and structured selection of supported evidence.

One currently documented candidate is `gpt-5.4-mini`.

| Unit | Published price |
|---|---:|
| 1 million input tokens | $0.75 |
| 1 million cached input tokens | $0.075 |
| 1 million output tokens | $4.50 |

At 2,000 ordinary input tokens and 300 output tokens, the illustrative cost is approximately **$0.00285 per generation**. Twenty such generations cost about $0.057, before retries, additional reasoning or other processing.

Source: [GPT-5.4 mini model documentation](https://developers.openai.com/api/docs/models/gpt-5.4-mini).

API content is excluded from training by default under the documented endpoint controls. Standard abuse-monitoring retention can extend to 30 days, with stated exceptions.

The customer must have appropriate rights to submit the input and remains responsible for output evaluation.

Sources: [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data), [OpenAI Services Agreement](https://openai.com/policies/services-agreement/).

**Failure behavior:** preserve the editor and permit manual writing. Reject malformed or unsupported results.

**Owner decision:** API account, explicit spending ceiling, model selection and approval of what information may be transmitted.

For the earliest version, submit only authorized structured requirements and founder-owned product facts. Exclude raw third-party conversation bodies unless their processing is cleared.

### Integration 4 — Telegram Bot API for engineering operations

**Purpose:** phone-to-development requests, deployment results, operational alerts and incident summaries.

The course explicitly allows phone text. Voice transcription is unnecessary for the deadline.

Telegram permits ordinary bot messaging without a per-message fee, with documented limits including roughly one message per second per chat and approximately 30 broadcast messages per second without paid broadcasting.

Sources: [Telegram Bot FAQ](https://core.telegram.org/bots/faq), [Bot API](https://core.telegram.org/bots/api), [Bot Developer Terms](https://telegram.org/tos/bot-developers).

Use Telegram's webhook `secret_token` verification, permitted chat and user identifiers, update deduplication and per-command authorization.

Telegram's webhook secret header is an authentication mechanism. It is not a GitHub-style HMAC payload signature.

**Failure behavior:** retain pending engineering requests durably, prevent duplicate execution, and provide a second operational alert channel where possible.

**Owner decision:** create the bot and approve the participating accounts and transmitted operational information.

Do not count this integration toward the three product APIs unless it also implements an approved, meaningful customer-facing workflow.

### Existing social-platform candidates

| Source | Current finding | Decision |
|---|---|---|
| Reddit | Commercial use requires separate agreement and explicit written approval. Price remains unknown. | Block live deployment |
| X | Post reads cost $0.005 each. Eligible creation costs $0.015 or $0.200 with a URL. Self-service replies require the original author to mention the replying account or quote its post. | Exclude cold Discover replies |
| Threads | Public keyword search requires approval. Limit of 2,200 counted queries per user across apps in a rolling 24 hours. | Prepare an approval path |
| Bluesky | The recorded source-access probe returned 403. Paid display, processing and reliable access remain unresolved. | Investigate separately |
| Hacker News | The official feed is technically accessible, but the 30-product recurrence study failed. | Research reference only |

Official references: [Reddit Data API Terms](https://redditinc.com/policies/data-api-terms), [Reddit Responsible Builder Policy](https://support.reddithelp.com/hc/en-us/articles/42728983564564-Responsible-Builder-Policy), [X pricing](https://docs.x.com/x-api/getting-started/pricing), [X reply restrictions](https://docs.x.com/x-api/posts/manage-tweets/integrate), [Threads keyword search](https://developers.facebook.com/documentation/threads/keyword-search), [Bluesky API reference](https://docs.bsky.app/docs/api/app-bsky-feed-search-posts), [HN API](https://github.com/HackerNews/API).

**No source presently supports an unconditional promise of live commercial Discover coverage.**

### Common integration resilience contract

Initial proposed settings, subject to measurement:

| Operation | Timeout | Retry policy |
|---|---:|---|
| Source read | 5 seconds | Up to two transient retries |
| Identity metadata retrieval | 3 seconds | One bounded retry |
| LLM generation | 15 seconds | At most one safe retry within the request budget |
| Notification | 5 seconds | Retry transient failures with deduplication |
| Public reply | 10 seconds | No automatic retry following ambiguous dispatch |

All adapters should implement:

- Connection and total deadlines.
- Exponential backoff with jitter.
- Respect for provider `Retry-After`.
- Separate circuit breakers per dependency.
- Per-workspace cost and quota budgets.
- Deterministic CI mocks.
- Error translation and operational metrics.
- Explicit handling of `401`, `403`, `429` and provider failures.

A reasonable initial circuit-breaker configuration is five consecutive transient failures, a 60-second open interval and a controlled half-open probe. Treat those values as proposed tuning parameters.

## 1.12 Eight architecture red flags

| Red flag | Finding and correction |
|---|---|
| **1. Shallow module** | Avoid exposing `fetch → classify → rank → save` to application callers. Expose a single conversation observation operation. |
| **2. Information leakage** | Convert provider response formats into domain observations inside adapters. The frontend must never interpret provider-specific restrictions independently. |
| **3. Temporal decomposition** | Organize code around Discover decisions, evidence, source permissions and publishing responsibilities. |
| **4. Pass-through methods** | Avoid controller-service-repository wrappers that forward identical inputs without adding policy or transaction ownership. |
| **5. Split ownership** | PostgreSQL owns durable conversation and publication state. Redis transports work. |
| **6. Two ways to do one task** | All permitted publishing reaches one gateway. No separate admin, worker or model publishing path. |
| **7. Importable internals** | Restrict provider credentials and write adapters to their owning modules. Enforce import boundaries in CI. |
| **8. Hand-synced lists** | Generate API types from OpenAPI. Derive tier displays from one definition. Keep one authoritative provider capability policy. |

## 1.13 Security and privacy

[CRITICAL] (confidence: 9/10) docs/product/ceo-review.md:331 — The proposed system introduces credentials capable of acting under someone else's identity without specifying sufficient operational isolation.

Required controls:

- Least-privilege OAuth scopes.
- Encrypted credential storage using a secret manager.
- Separate customer, deployment and engineering credentials.
- Workspace authorization checks on every resource.
- Server-validated publication permissions.
- Source-specific retention and deletion procedures.
- Plain-text rendering of external content.
- No automatic fetching of arbitrary user-supplied URLs.
- Sensitive log redaction.
- Audit events for permissions, generation and publication.
- Separate application and engineering-bot authorization.

The database should treat tenant isolation as a core invariant. Use composite ownership constraints and, where practical, PostgreSQL row-level security as additional protection.

### Kazakhstan hosting

[CRITICAL] (confidence: 9/10) final-project-requirements.md:251 — Selecting a course-approved foreign Kubernetes provider does not resolve `.kz` hosting compliance.

KazNIC's published guidance addresses the physical location of server equipment in Kazakhstan. Kazakhstan's legislation also contains requirements concerning the location of personal-data storage.

Sources: [KazNIC domain FAQ](https://www.nic.kz/ru/domains/faq), [KazNIC domain-holder guidance](https://www.nic.kz/ru/doc/reminder-domain-holder), [Kazakhstan personal-data law](https://old.adilet.zan.kz/rus/docs/Z1300000094).

**Recommendation:** prefer Kazakhstan-hosted Kubernetes or k3s infrastructure and local persistent storage, subject to registrar and legal verification.

A foreign Hetzner cluster should not be assumed suitable merely because the course lists Hetzner as an acceptable Kubernetes equivalent.

---

# Section 2 — Code quality review

## 2.1 Proposed repository organization

```text
apps/
  web/
  api/
    auth/
    products/
    discover/
    sources/
    composer/
    publication/
    experiments/
    infrastructure/
  worker/
  orchestrator/

landing/

docs/
  product/
  specs/
  adr/
  agents/
  infra/
  load-testing/

tests/
  unit/
  integration/
  contract/
  e2e/
  evals/
  load/

infra/
  environments/
  modules/
  kubernetes/
  observability/
```

Keep the worker entrypoint small. It consumes jobs and calls the same domain logic as the API.

The orchestrator is a privileged engineering system with a separate security boundary. It should not import private application credentials or customer content.

## 2.2 Shared code worth introducing

The following proposed callers have equivalent responsibilities under the plan.

| Shared component | Proposed callers | Contract |
|---|---|---|
| Conversation identity | Polling and webhook ingestion | Resolve one source observation to a canonical record |
| Requirement evaluator | Initial intake and evidence changes | Produce supported, unsupported or unknown results |
| Source capability evaluator | Queue, composer, publisher and Monitor | Return allowed actions and reasons |
| Material-change evaluator | Polling, webhook reconciliation and manual correction | Return the relevant change and new material version |
| Evidence renderer | Card and draft generation | Render approved factual statements |
| Provider resilience policy | Source reads, generation and notifications | Execute with operation-specific budgets |
| Tier definition | Landing cards, summaries and reveal | Resolve one tier and its proposed price |

These are design recommendations for future callers. There is currently no production duplication to remove.

Estimated implementation savings from sharing these policies are approximately 150–300 lines compared with independent implementations, offset by additional contract and integration tests. The primary benefit is consistent behavior.

Do not create a universal provider abstraction that assumes every platform supports reading, searching, drafting and posting.

## 2.3 Source permissions must be explicit

```text
SourceCapabilities
  can_search
  can_fetch
  can_display
  can_store
  can_process_with_model
  can_reply
  can_resolve_reply
  permitted_retention
  required_attribution
  approval_reference
  expires_at
```

An omitted or expired permission defaults to disabled.

The effective decision combines:

```text
platform permission
    AND application approval
    AND account authorization
    AND workspace authorization
    AND current thread eligibility
    AND operational availability
```

Each operation evaluates its own necessary permissions.

A source may legally support discovery without permitting redistribution. A viewable discussion may reject replies. A founder's account authorization cannot create a missing commercial agreement.

## 2.4 Error contract

Use stable domain error codes, for example:

```text
SOURCE_UNAVAILABLE
SOURCE_ACCESS_REVOKED
SOURCE_DISPLAY_FORBIDDEN
THREAD_LOCKED
THREAD_REMOVED
COMMENTABILITY_UNKNOWN
MANDATORY_REQUIREMENT_UNSUPPORTED
EVIDENCE_EXPIRED
GENERATION_FAILED
GENERATION_UNSUPPORTED_CLAIM
DRAFT_REVISION_CONFLICT
PUBLICATION_FORBIDDEN
PUBLICATION_UNKNOWN
PUBLICATION_ALREADY_IN_PROGRESS
PLATFORM_SENDING_DISABLED
```

Each error must define:

- What the user sees.
- Whether existing text remains available.
- Whether retry is appropriate.
- Which operational metric increases.
- What information is safe to log.

## 2.5 Existing landing tests require revision

[CRITICAL] (confidence: 10/10) scripts/check-landing.cjs:61 — The existing check rejects every form and input. DR42 and DR45 require a functional checkout interaction without JavaScript.

[CRITICAL] (confidence: 10/10) scripts/check-landing.cjs:94 — The existing page-wide assertion that nothing was sent or stored conflicts with hosted first-party measurement.

[INFORMATIONAL] (confidence: 10/10) landing/index.html:107 — The current FAQ still claims EarsBurning never posts, which conflicts with the future D7 target.

Revise these assertions specifically. Retain the underlying privacy and no-unintended-network guarantees.

Use two execution profiles:

- **Local preview:** zero external requests and simulated checkout.
- **Hosted experiment:** allowlisted first-party navigation and event submissions.

A successful local test must never be presented as evidence that hosted measurement works.

---

# D14.8 and DR45 — Honest conversion measurement

[CRITICAL] (confidence: 10/10) docs/product/landing-plan.md:20 — An access-log entry for the reveal page does not establish that a visitor intentionally activated Continue.

A crawler, messaging preview, prefetched URL, refresh, browser history restoration or manually opened URL can reproduce that request.

D14.8 needs a small first-party server component.

## Recommended checkout flow

```text
GET /?p=<opaque-participant-token>
             |
             v
        Landing page
             |
       Reserve activated
             |
             v
GET /reserve/starter?p=<token>
             |
       Order summary
        Due today $0
             |
     Continue activated
             |
             v
POST /continue/starter
     participant token
     signed attempt token
             |
   Validate and deduplicate
   Record intentional action
             |
       HTTP 303 redirect
             |
             v
GET /reserved/starter?p=<token>
             |
     Informational reveal
```

### Without JavaScript

Use a native HTML form for Continue.

The server creates a short-lived signed attempt token bound to the participant, experiment, selected tier and attempt identifier.

On submission:

1. Validate the tier against the authoritative tier definition.
2. Validate the participant and signed attempt token.
3. Verify the expected request origin where available.
4. Insert the event transactionally.
5. Deduplicate repeated submissions.
6. Return a redirect to the informational reveal.

The reveal page records no conversion.

### With JavaScript

Use the same form and the same server endpoint.

JavaScript may enhance navigation, preserve composer text, show progress and improve focus management.

It must not be the sole source of the conversion event.

Avoid parallel event submission from both a click listener and a native form.

### Intent limitations

A valid POST is substantially stronger evidence than a reveal GET. It still cannot prove conclusively that a unique human activated the control.

Bots can submit forms and personal links can be forwarded.

Report the unit honestly as a qualified personal-link identifier with an accepted continuation event. Record known forwarding or automation separately.

### Landing and Reserve events

A GET request to the Reserve URL also has potential prefetch and crawler contamination.

For stronger measurement, use native POST forms for both Reserve and Continue, followed by redirects to the appropriate GET pages.

This is my preferred implementation. It preserves distinct URLs, browser navigation and no-JavaScript operation while measuring both intentional actions.

If Reserve remains an ordinary link, report it as a summary-page request unless an additional activation signal is available.

### Pricing exposure

A server access log cannot determine whether the visitor saw the pricing section.

Two honest options exist:

- Measure viewport exposure through a minimal first-party JavaScript event.
- Mark pricing exposure as unavailable for visits without JavaScript.

Do not use a landing request as a substitute for pricing exposure.

## Event schema

```text
experiment_id
participant_key
cohort
event_type
tier
attempt_id
occurred_at
measurement_version
```

Suggested events:

```text
landing_requested
pricing_visible
reserve_activated
summary_requested
continue_activated
reveal_requested
```

Keep raw personal identifiers out of shared access logs. Use opaque, high-entropy participant tokens and an isolated mapping for recruitment.

Set restrictive referrer policy and prevent identifiers from leaking through external links. Avoid storing full URLs, IP addresses and browser identifiers in application telemetry unless genuinely justified.

The proposed experiment can work without cookies or third-party analytics.

## Frozen metric

Preserve D14.4.

| Rule | Implementation |
|---|---|
| Eligible population | Prequalified segment-A visitors |
| Denominator | Distinct eligible participant identifiers with qualifying landing visits |
| Primary numerator | Participants whose first accepted Continue is Starter $19 |
| Secondary numerator | Participants with a Continue on any tier |
| Repeat presses | One participant counted once |
| Pro followed by Starter | Counts toward any-tier, excluded from Starter-first |
| Untagged traffic | Separate unknown cohort |
| Internal QA and course demonstrations | Excluded cohort |
| Window | First 20 qualified visitors or 14 days from first external exposure |
| Fewer than 20 | Counts only |
| 3+ Starter-first continuations among 20 | Prepare the next authorized pilot |
| 1–2 | Inconclusive |
| 0 | Investigate qualification, exposure, trust and technical failures |

Freeze the treatment of automated previews and technical failures before the first exposure.

A page load from a messaging preview can contaminate the denominator. Exclude identifiable automatic fetches using predeclared rules and disclose the remaining uncertainty. Do not selectively exclude people who saw the page and declined.

If no trustworthy measurement is available, report the smoke test as unexecuted or technically inconclusive.

**Access logs remain useful for reconciliation and operational diagnostics. The accepted application event is the conversion record.**

---

# Section 3 — Test review

## 3.1 Current coverage

The reviewed repository contains GitHub workflow tests and a landing browser check.

The full application's authentication, persistence, source synchronization, queue state, AI assistance, publishing and infrastructure remain uncovered.

No application coverage percentage can presently be established.

## 3.2 Codepath diagram

```text
Authenticated request
        |
        +-- Invalid identity ----------------------> 401
        +-- Wrong workspace -----------------------> 403
        +-- Invalid schema ------------------------> 422
        |
        v
  Application command
        |
        +-- Submit reference
        |      +-- Processing forbidden ----------> Reject
        |      +-- Duplicate ---------------------> Existing record
        |      +-- Valid -------------------------> Record observation
        |
        +-- Read queue
        |      +-- No items ----------------------> Empty explanation
        |      +-- Source stale ------------------> Gap indicator
        |      +-- Items -------------------------> Bounded page
        |
        +-- Save review
        |      +-- Revision conflict -------------> 409/412
        |      +-- Valid -------------------------> Decision + outbox
        |
        +-- Generate
        |      +-- Permission missing ------------> Disabled
        |      +-- Provider failure --------------> Preserve text
        |      +-- Evidence failure --------------> Reject output
        |      +-- Draft revision changed --------> Offer replacement
        |      +-- Valid -------------------------> Editable suggestion
        |
        +-- Publish
               +-- Ineligible --------------------> No external call
               +-- Duplicate ---------------------> Existing attempt
               +-- Confirmed rejection -----------> Preserve text
               +-- Ambiguous result --------------> UNKNOWN
               +-- Confirmed success -------------> Link to reply
```

## 3.3 User-flow diagram

```text
Founder signs in
       |
Creates product and records verified facts
       |
Connects permitted source or supplies reference
       |
       +--- Source unavailable --> Last check and coverage gap
       |
Reviews conversation
       |
       +--- Already known ------> Suppress repeat
       +--- Irrelevant ---------> Record reason
       +--- Too late -----------> Close
       +--- Missing information -> Wait
       +--- Would answer -------> Composer
                                    |
                          Write or request draft
                                    |
                          Review account and text
                                    |
                   +----------------+----------------+
                   |                                 |
             Sending unavailable              Sending permitted
                   |                                 |
             Explain restriction              Explicit Post
                                                     |
                                          Result or reconciliation

Later observation
       |
       +--- Same information ---> No interruption
       +--- Choice closed ------> Close quietly
       +--- Useful new fact ----> Return once for review
```

## 3.4 Minimum automated test plan

Each proposed test below protects a specific behavior currently missing from the application coverage. Tests should use production interfaces and controlled provider substitutes.

| Proposed test file | Type | Required assertions |
|---|---|---|
| `tests/unit/test_requirements.py` | Unit | Missing capability suppresses suggestion, expired evidence becomes unknown |
| `tests/unit/test_conversation_state.py` | Unit | Replay both case-8 histories and require opposite day-four decisions |
| `tests/unit/test_material_changes.py` | Unit | Duplicate, reordered and irrelevant observations do not resurface |
| `tests/unit/test_source_permissions.py` | Unit | Missing permission denies the affected operation independently |
| `tests/unit/test_draft_validation.py` | Unit | Unsupported price, invented URL, missing evidence and injection fail validation |
| `tests/integration/test_tenant_isolation.py` | Integration | Another workspace cannot obtain or modify protected resources |
| `tests/integration/test_ingestion.py` | Integration | Duplicate webhook and concurrent polling create one record |
| `tests/integration/test_outbox.py` | Integration | Process crash between database commit and queue publication loses no decision |
| `tests/integration/test_publication.py` | Integration | D13 rules, concurrent presses, ambiguous timeout and kill switch |
| `tests/integration/test_removal.py` | Integration | Deleted source content disappears from controlled stores and derived views |
| `tests/contract/test_openapi.py` | Contract | Generated client and implemented operations agree with the authored contract |
| `tests/contract/test_providers.py` | Contract | Provider errors, signatures, limits, changed response shapes and token revocation |
| `tests/e2e/discover.spec.ts` | Browser E2E | Sign in, configure product, review, reload, receive material change and revisit |
| `tests/e2e/composer.spec.ts` | Browser E2E | Preserve edits across generation, navigation and server failure |
| `tests/e2e/checkout.spec.ts` | Browser E2E | All tiers, JavaScript disabled, keyboard operation, duplicate submissions and direct reveal |
| `tests/evals/reply_grounding.py` | Evaluation | Supported claims, structured output, unsafe content rejection and latency |

A passing provider mock establishes application behavior under the modeled responses. It does not prove provider approval or live delivery.

## 3.5 Stateful concurrency tests

Establish a small independent reference model using event sequences and expected decisions.

Test deterministic interleavings involving:

1. Two workers receiving the same update.
2. A worker crashing after committing an observation.
3. A source deletion arriving before an older webhook.
4. A worker lease expiring while another worker claims the job.
5. A founder editing a draft while generation completes.
6. Two browser tabs pressing Post.
7. A successful provider submission followed by a lost response.
8. A kill switch activated while a request is being prepared.
9. A busy customer continuously submitting updates while another waits.
10. Recovery following Redis restart.

Preserve every discovered failure as a regression case.

The key invariants are:

```text
One conversation per product and canonical thread.
One resurface per material version.
No stale observation resurrects deleted content.
No generated result silently replaces newer text.
No publication without explicit authorization.
No automatic second publication following an unknown result.
```

## 3.6 LLM evaluation

The course explicitly requires deterministic evaluations for AI product features.

Start with:

- The 22 reviewed conversation requests.
- The 44 reference decisions.
- The nine existing draft examples.
- Both case-8 histories.
- Synthetic adversarial requests.
- Missing and expired product facts.

Measure:

| Metric | Proposed release requirement |
|---|---|
| Unsupported factual claims in golden cases | 0 |
| Unauthorized generated URLs | 0 |
| Drafts generated without activation | 0 |
| Unauthorized posting attempts | 0 |
| Existing text overwritten without consent | 0 |
| Replay decisions | All required branches correct |
| Model failure handling | All failure cases retain the draft |
| Model latency and token cost | Report by prompt and model version |

Compare against a short deterministic cue and a simple prompt using the same authorized facts.

The existing dataset is small and has already been examined during product research. Passing it cannot establish real-world relevance or commercial value. Maintain a separate held-out set before making quality claims.

## 3.7 Landing measurement test matrix

| Scenario | Expected number of conversions |
|---|---:|
| Open landing only | 0 |
| Open order summary | 0 |
| Directly open reveal URL | 0 |
| Crawler requests reveal URL | 0 |
| Refresh reveal page repeatedly | 0 |
| Browser Back and Forward | 0 additional |
| Continue with JavaScript | 1 |
| Continue without JavaScript | 1 |
| Double-click Continue | 1 |
| Retry after response loss | 1 |
| Continue on Pro, then Starter | 1 any-tier, 0 Starter-first |
| Expired or invalid attempt token | 0 |
| Internal QA participant | 0 primary |
| Missing participant token | 0 primary |
| Database unavailable | No fabricated success event |

Also exercise DR48's themes, keyboard navigation, script failure, screen-reader announcements, reduced motion, enlarged text and 320px reflow.

### Tests to retire or replace

Replace the old absolute prohibition on forms, the global no-storage claim and obsolete local-only checkout assumptions.

Retain the historical evidence check, responsive checks, keyboard behavior, external-request restrictions, simulated Post reply guarantees and no-cookie requirement for the smoke test.

---

# Section 4 — Performance review

## 4.1 The application's expensive paths

[INFORMATIONAL] (confidence: 8/10) docs/product/ceo-review.md:385 — The performance section identifies source and LLM latency, but leaves database access patterns, load amplification and queue throughput unspecified.

The main application risks are:

1. Polling independently for every product.
2. Loading conversation history once per queue card.
3. Re-evaluating every conversation whenever a product fact changes.
4. Repeatedly retrieving the same external content.
5. Long-lived database transactions during provider calls.
6. Unbounded queue and audit retention.
7. Synchronous model requests dominating API capacity.

### Proposed controls

- Default queue size of 20, maximum 50 per page.
- Cursor-based pagination.
- Precomputed opportunity summaries.
- Separate history endpoint.
- Batch fact and status retrieval.
- No model calls while rendering the queue.
- No database lock held during an external network request.
- Provider-specific quotas.
- Bounded queue retention and dead-letter alerts.
- Version-based invalidation.
- Cache public assets heavily and private application data conservatively.

Initial indexes should support:

```text
opportunities(product_id, state, updated_at, id)
thread_events(thread_id, occurred_at, id)
source_syncs(next_poll_at)
review_states(user_id, opportunity_id)
outbox(available_at) WHERE published_at IS NULL
publication_attempts(connection_id, target_id, status)
```

Validate them against query plans and measured database behavior.

## 4.2 Source polling economics

The source study already demonstrates that retrieval cost can dominate.

Four queries every 15 minutes produce **384 requests per product per day**.

| Products | Requests/day before pagination and retries |
|---:|---:|
| 1,000 | 384,000 |
| 10,000 | 3,840,000 |
| 100,000 | 38,400,000 |

These are request counts. X may charge according to returned resources, so multiplying every request by the post-read price would be incorrect.

At the modeled 1,500 billable X reads per product per month:

| Products | Monthly billable reads | Read cost at $0.005 |
|---:|---:|---:|
| 1,000 | 1.5 million | $7,500 |
| 10,000 | 15 million | $75,000 |
| 100,000 | 150 million | $750,000 |

This is a workload illustration, not evidence that the applicable access tier permits those volumes.

The application must measure cost per useful conversation, cost per timely founder decision and cost per paying product.

## 4.3 Reconcile the two pricing models

[INFORMATIONAL] (confidence: 10/10) docs/product/pricing-strategy.md:52 — The $19 renewal contribution in this file is $11.15, while the CEO review quotes $10.35 from a separate workload model.

Both calculations can be correct.

| Assumption | Pricing strategy | Independent discovery review |
|---|---:|---:|
| Price | $19 | $19 |
| Payment benchmark | $1.45 | $1.45 |
| Hosting and service allowance | $3.00 | $3.00 |
| Search and processing | $3.40 | $4.20 |
| Renewal contribution | **$11.15** | **$10.35** |
| First-month contribution | $8.75 | $8.35 |

The second model includes additional source reads and draft costs. See `discovery-pricing-review.md:62–85`.

Use **$10.35 as the conservative baseline**, with the full assumptions attached.

### Operator time

| Operator cost per hour | Maximum minutes before consuming $10.35 |
|---:|---:|
| $10 | 62.1 |
| $15 | 41.4 |
| $20 | 31.1 |
| $30 | 20.7 |
| $40 | 15.5 |

At $20 an hour, the operator has approximately one minute per customer per day.

That is a break-even ceiling before other omitted costs.

Five cards per day for 30 days would leave about **12 seconds of operator time per card**, including sourcing, verification, deduplication and customer support.

The concierge experiment is suitable for learning. Its labor requirements are commercially dangerous.

### Scale economics

Assuming one paying product per customer and the unchanged $10.35 workload:

| Paying customers | Monthly revenue | Modeled contribution before additional operator and fixed costs | Operator hours at 31 min/customer |
|---:|---:|---:|---:|
| 1,000 | $19,000 | $10,350 | 517 |
| 10,000 | $190,000 | $103,500 | 5,167 |
| 100,000 | $1,900,000 | $1,035,000 | 51,667 |

These are projections. The course requires an eventual measured cost model including cloud spending, effective source costs, AI usage, CAC and payback. None is established by this arithmetic.

## 4.4 Load testing — 1K to 100K

[CRITICAL] (confidence: 10/10) final-project-requirements.md:215 — The required load suite must combine real browser interactions and protocol traffic. A health-endpoint benchmark or an API-only report cannot satisfy it.

Use a separate configurable k6 suite with Chromium browser scenarios and protocol-level virtual users.

### Workload model

Proposed baseline:

- One active session per user during a 15-minute observation window.
- Mean session duration of three minutes.
- Twelve application API requests per session.
- Realistic pauses between actions.
- Browser traffic included in the total workload.
- Metered external services replaced by deterministic provider simulations.

Applying Little's Law:

```text
Session arrival rate = target users / 900 seconds

Concurrent sessions = arrival rate × 180 seconds

Target API RPS = arrival rate × 12 requests
```

| Target active users | Concurrent sessions | Real browsers | Protocol VUs | Target API RPS |
|---:|---:|---:|---:|---:|
| 1,000 | 200 | 10 | 190 | 13.3 |
| 5,000 | 1,000 | 20 | 980 | 66.7 |
| 10,000 | 2,000 | 30 | 1,970 | 133.3 |
| 25,000 | 5,000 | 50 | 4,950 | 333.3 |
| 50,000 | 10,000 | 75 | 9,925 | 666.7 |
| 75,000 | 15,000 | 100 | 14,900 | 1,000 |
| 100,000 | 20,000 | 150 | 19,850 | 1,333.3 |

**These are proposed targets, with zero measured results.**

The interpretation is 100,000 active users over 15 minutes, with 20,000 concurrent sessions. If the instructor requires 100,000 concurrent sessions, this configuration needs an additional fivefold concurrency scenario.

That interpretation should be settled explicitly.

### Personas

| Persona | Share | Journey |
|---|---:|---|
| Reader | 60% | Sign in, open queue, inspect evidence and history |
| Reviewer | 25% | Review a conversation, label it, save a draft |
| Product manager | 10% | Update facts, change filters, inspect resulting decisions |
| Async-heavy user | 5% | Submit authorized references, request simulated generation, inspect results |

Browser scenarios must actually type, click, navigate and submit forms.

Use authentic application sessions for isolated test identities. Do not direct mass login traffic at a third-party identity provider or consume paid model credits during load tests.

### Proposed SLOs

| Operation | Initial target |
|---|---|
| Queue retrieval | p95 below 300 ms |
| Card retrieval | p95 below 350 ms |
| Review mutation | p95 below 500 ms |
| Accepted asynchronous request | p95 below 500 ms |
| Application error rate | Below 1% |
| Queue freshness | Defined per approved source |
| Duplicate external sends | Zero |
| Successful experiment duplicates | Zero |
| Critical production alert | Delivered in under two minutes |

These are engineering objectives subject to measurement.

### Load-test execution

For every tier:

1. Warm up.
2. Ramp gradually.
3. Hold sustained load.
4. Measure browser and backend behavior simultaneously.
5. Verify persistent state after the run.
6. Capture the first bottleneck.
7. Apply one justified improvement.
8. Repeat the same workload.
9. Preserve before-and-after results.

Record:

- Target and achieved traffic.
- Browser and protocol concurrency.
- Actual session completion.
- API p50, p95 and p99.
- LCP, FCP, INP and frontend errors.
- Database CPU, connections and pool wait.
- Redis backlog and oldest pending job.
- Pod replicas and resource saturation.
- Error rates.
- Estimated infrastructure cost.
- Load-generator CPU and memory.

A saturated generator invalidates conclusions about the application.

---

# Infrastructure and engineering delivery

## 5.1 Minimum production topology

```text
app.example.kz   -> Production web
api.example.kz   -> Production API
dev.example.kz   -> Development environment
obs.example.kz   -> Protected observability

              Registry
                 |
          Kubernetes cluster
          /                \
     dev namespace      prod namespace
       web/api            web/api
       worker             worker
          |                  |
       Isolated data and credentials
                 |
          PostgreSQL + PgBouncer
                 |
                Redis

       OTel Collector -> Grafana stack
```

The domain above is illustrative.

Use infrastructure as code for networking, cluster resources, registry, database, DNS, TLS and permissions wherever supported.

### Required delivery controls

- TLS automation, HTTPS redirects and HSTS.
- TLS 1.2/1.3 and SSL Labs A/A+ evidence.
- Ingress request limits and security headers.
- Non-root containers and image vulnerability scanning.
- Separate development and production environments.
- Startup, readiness and liveness probes.
- Resource requests and limits.
- HPA and disruption budgets.
- Automated rolling deployment and rollback.
- Forward-compatible migrations.
- External secrets and keyless CI authentication.
- Daily backups and a demonstrated restore.
- Infrastructure budget alarms.

A single k3s node may demonstrate orchestration, but it cannot establish node-level high availability. Disclose that limitation if used.

## 5.2 Multi-agent orchestrator

The course's graph concerns **engineering delivery**. It does not require several AI agents to inspect every customer conversation.

Building a multi-agent product pipeline would increase operational cost while introducing more opportunities for unsupported recommendations.

Use a deterministic engineering graph.

```text
Authorized phone text
        |
Webhook authentication + deduplication
        |
Create or identify labelled GitHub Issue
        |
Necessity validator
   |             |
Reject         Approve
   |             |
Phone reply    PM/spec agent
                  |
           Architecture review
                  |
            Development agent
            isolated branch
                  |
             QA / security
             /          \
          Failed        Passed
            |              |
        Budget left?     Open PR
         /       \         |
       Yes       No     Deploy DEV
        |         |        |
       Dev     Escalate   Phone evidence
                            |
                      Human approval
                            |
                       Promote PROD
```

Persist at minimum:

```text
agent_runs
  run_id
  issue_number
  requester
  state
  current_node
  branch
  pr_number
  started_at
  finished_at
  token_budget
  cost_budget
  consumed_tokens
  consumed_cost

agent_steps
  run_id
  node
  attempt
  input_reference
  result
  evidence_reference
  duration
  error_code
```

The graph must resume after a process restart and stop when its budget is exhausted.

The phone response should include the Issue, pull request, development URL, test report, cost and remaining risks.

Enforce the existing repository contribution rules. No engineering agent may push directly to `main`.

## 5.3 Production on-call responder

```text
SLO breach
    |
    +--> Immediate phone alert
    |
    +--> Read-only diagnostic agent
             |
             +--> OTel metrics
             +--> Representative traces
             +--> Sanitized logs
             +--> Recent deployment metadata
             |
             v
       Evidence-backed diagnosis
             |
       Phone follow-up
```

The responder must have no deployment, database mutation or shell administration permissions.

If the model is unavailable, the original alert remains deliverable.

## 5.4 Skills and CI

The existing gstack installation is useful, but installation alone does not satisfy the course.

Document actual use of at least ten external skills and create three product-specific ones:

1. **Discover invariant reviewer** — checks conversation identity, requirement evidence, deduplication and resurfacing.
2. **Source permission and publishing reviewer** — verifies provider capabilities and every D13 safeguard.
3. **OpenAPI drift reviewer** — verifies generated clients, contract validation and compatibility.

The CI pipeline should enforce linting, typing, unit tests, database integration tests, contract tests, browser tests, secret scanning, image scanning and the existing Issue workflow check.

---

# Failure modes registry

Every entry below is a proposed implementation and verification requirement. None of the application-level mitigations has been demonstrated in the reviewed repository.

| ID | Severity | Failure | Response and user visibility | Verification |
|---|---|---|---|---|
| F01 | Critical | Source revoked or inaccessible | Disable source, show last success and gap | Inject 403 and revoked credentials |
| F02 | High | Provider rate limit | Back off, expose delayed refresh | Inject 429 and retry headers |
| F03 | Critical | Forbidden content processed | Deny operation and remove prohibited derivatives | Permission matrix and removal test |
| F04 | High | Duplicate source event | Ignore duplicate, retain one conversation | Concurrent webhook and polling test |
| F05 | High | Out-of-order delivery | Preserve current state and tombstones | Replay permutations |
| F06 | High | Incorrect cross-post merge | Preserve separate records unless verified | Similar requests from distinct buyers |
| F07 | High | Missing or expired evidence | Show unknown | Fact-expiry tests |
| F08 | High | False resurfacing | Suppress unchanged audience-facing decisions | Material-version tests |
| F09 | High | Model outage | Keep draft, show generation error | Timeout and refusal tests |
| F10 | Critical | Injected or invented claim | Reject proposed draft | Adversarial golden cases |
| F11 | High | Late generation overwrites edits | Require replacement choice | Concurrent browser editing |
| F12 | Critical | Stolen or misapplied account token | Revoke, disable sending, alert | Credential isolation and authorization tests |
| F13 | Critical | Wrong account or target | Reject stale binding before dispatch | Account and target change tests |
| F14 | Critical | Duplicate public reply | Block duplicate attempt | Concurrent submission tests |
| F15 | Critical | Provider accepted post but response lost | Record UNKNOWN and reconcile | Simulated post-success timeout |
| F16 | Critical | Kill switch unavailable | Fail closed for publication | Kill-switch dependency outage |
| F17 | Critical | Workspace data exposed | Deny unauthorized access | Cross-tenant API tests |
| F18 | High | Redis unavailable | Preserve PostgreSQL outbox, expose delayed updates | Queue outage and recovery |
| F19 | High | Worker crashes | Recover pending job without duplicate effect | Terminate worker during processing |
| F20 | Critical | Database unavailable | Return controlled failure and preserve local text | Pool exhaustion and outage tests |
| F21 | Critical | Showcase permission withdrawn | Immediately suppress controlled publication | Withdrawal and cache invalidation |
| F22 | High | Crawler inflates checkout intent | Require valid submission and deduplicate | Direct GET and preview tests |
| F23 | High | Event storage unavailable | Show technical failure, record no fabricated conversion | Database failure during Continue |
| F24 | Critical | Personal link leaks | Redact identifiers and prevent external referrer disclosure | Network and log inspection |
| F25 | High | Phone webhook replay | Deduplicate and return existing run | Repeated delivery |
| F26 | Critical | Engineering agent exceeds authority | Stop execution and escalate | Unauthorized command and environment tests |
| F27 | High | Agent budget exhausted | Stop and notify owner | Forced budget exhaustion |
| F28 | High | Production responder unavailable | Deliver ordinary alert independently | Disable diagnostic dependency |
| F29 | Critical | Pilot-arm leakage or deletion failure | Isolate access and verify deletion | Pilot tabletop and withdrawal drill |
| F30 | Critical | Deployment breaks application | Automatic rollback after failed health or SLO checks | Controlled failed deployment |

The most dangerous silent failures are stale conversations represented as current, unsupported product claims, duplicate public replies and inflated commercial intent.

The earlier CEO registry correctly identified several of these risks. Its zero-critical-gaps conclusion describes planned safeguards, without implementation evidence.

## Required chaos drills

### Drill A — Application pod termination

- Establish normal traffic.
- Terminate an application pod.
- Observe service continuity and recovery.
- Measure errors and replacement time.
- Verify alert delivery where the configured threshold is crossed.
- Record the responder's explanation.

### Drill B — Source provider 503

- Inject controlled provider failures through an isolated provider substitute.
- Verify bounded retries and circuit opening.
- Confirm that existing queues remain usable.
- Confirm visible source freshness degradation.
- Verify the phone alert arrives within two minutes.
- Verify the responder identifies the failed dependency.
- Restore the provider and measure recovery.

Produce one genuine blameless postmortem and runbooks covering source outages, publication uncertainty, database exhaustion, queue backlog and failed deployment.

---

# CEO plan versus binding course requirements

| Conflict | CEO plan | Course requirement | Smallest honest resolution |
|---|---|---|---|
| Application implementation | Strategy and local demonstration | Live full-stack application | Authorize a narrow persistent Discover release |
| Source integrations | Deferred | Three real product APIs | Approve identity, controlled conversation intake and requested AI assistance |
| Billing | Deferred | Multiple real APIs, commercial evidence | Keep billing deferred and use other meaningful APIs |
| Hosting | Deferred in D12 | Live `.kz` deployment | Apply D14's publishing amendment and authorize application hosting separately |
| Messenger delivery | Deferred | Phone development and alerts | Use Telegram strictly for engineering operations |
| Automated work | No background drafting or sending | Multi-agent engineering workflow | Isolate development agents from customer actions |
| Local-only landing | Zero network | Live priced smoke test | Maintain separate local and hosted profiles |
| No analytics | Earlier prohibition | Measured commercial intent | Minimal first-party experiment events under D14 |
| $19 only | D3 | D14 smoke-test pricing | Show $19/$39/$79 as hypotheses, retain $19 as the primary test |
| Three mandatory modules | Discover → Monitor → Showcase | Deep end-to-end application | Implement Discover first and specify extension contracts |
| Unauthorized pilot | No concierge execution | Real users and validation | Obtain separate approval and report eligibility honestly |
| No production infrastructure | Deferred | Kubernetes, IaC, OTel and scaling | Start platform work immediately under its own Issues |
| No forecasted adoption | Demand unresolved | 20 external users or five active teams | Report actual acquisition, with missing requirements explicitly disclosed |

## Additional course risks

[CRITICAL] (confidence: 10/10) final-project-requirements.md:121 — An early seven-day walking skeleton cannot be recreated retrospectively during the final day.

[CRITICAL] (confidence: 10/10) final-project-requirements.md:122 — A newly launched application cannot produce genuine day-seven retention evidence before tomorrow's deadline.

[CRITICAL] (confidence: 10/10) final-project-requirements.md:124 — Three genuine post-launch feedback-to-shipment cycles require real feedback and evidence of delivery. Simulated agent runs cannot establish them.

[CRITICAL] (confidence: 10/10) docs/product/research-synthesis.md:212 — The existing demand-proof count remains conditional on the instructor's comparator ruling and completion of additional methods.

The research supports implementing a targeted solution to a demonstrated problem. The commercial demand and willingness-to-pay requirements remain incomplete.

No engineering design removes those elapsed-time constraints.

---

# Deadline execution plan

## What is feasible in approximately 24 hours?

A fully production-grade product satisfying every binding requirement is not realistic from this baseline.

A useful, defensible partial submission is possible if the team makes immediate decisions, works concurrently and resists adding secondary features.

The course strongly prefers four people and requires instructor approval for teams of three. The team currently has three named roles; the full-stack/API role is assigned to a fourth member who is not yet named.

**Assign that responsibility immediately.**

## P0 — Required by the deadline

Priority means the team should attempt and preserve evidence for these deliverables before spending time on anything else. It does not guarantee completion.

### Product track

- Finalized engineering and design review artifacts.
- Documented changes arising from review.
- Accurate Discover demonstration.
- Hosted three-tier smoke test if authorized.
- First-party intentional-action measurement.
- Interim actual counts or an explicit unexecuted-test statement.
- Reconciled unit economics.
- Accurate status of demand-proof requirements.

### Application track

- Versioned product and architecture specifications.
- OpenAPI 3.1 source-of-truth contract.
- Generated frontend client.
- Authentication and tenant isolation.
- One persistent product and evidence configuration.
- Conversation intake.
- Stateful review queue.
- Both case-8 change histories.
- Required tests and a working browser journey.
- Actual integration evidence wherever accounts and permissions permit.

### Engineering automation track

- Persisted engineering execution graph.
- One real phone text request.
- Labelled GitHub Issue and dedicated branch.
- Spec, implementation, QA and automatic development deployment.
- Evidence returned to the phone.
- Hard execution budget.
- Read-only incident responder.
- Skills inventory with actual evidence.

### Platform track

- Approved `.kz` domain and hosting.
- Internet-facing HTTPS.
- Kubernetes deployment with separate development and production.
- Infrastructure as code.
- PostgreSQL, pooling and Redis.
- Application tracing, metrics and dashboards.
- Phone alerts.
- Progressive load suite.
- Controlled chaos and recovery evidence.

## Proposed time allocation

Assumes four effective parallel workstreams, immediate availability of infrastructure and no extended approval delays.

| Time remaining | Product | Application | Agent systems | Platform |
|---|---|---|---|---|
| T−24 to T−21h | Freeze claims, experiment rules | Contract and data model | Graph and run schema | Domain, hosting, IaC |
| T−21 to T−15h | Landing and event flows | Core API and queue | Phone intake and Issue flow | Cluster, database and ingress |
| T−15 to T−10h | QA and approved exposure | UI, persistence and integration adapters | QA graph and development deployment | OTel, alerts and load environment |
| T−10 to T−6h | Record genuine evidence | E2E and concurrency fixes | Demonstrate complete run | Progressive load and tuning |
| T−6 to T−3h | Interim report | Release stabilization | Evidence and failure recovery | Chaos and restore drills |
| T−3 to deadline | Defense preparation | Critical fixes only | Final reports | Evidence capture and submission |

This is an aggressive rescue schedule. It assumes relevant experience and working accounts.

### Stop adding features when six hours remain

At that point, prioritize:

- One complete observable journey.
- Recovery from failures.
- Accurate evidence.
- Repository integrity.
- Submission readiness.

Do not spend the last hours implementing a second product module, payment provider, voice transcription or decorative UI.

## P1 — Document as next

| Deliverable | Reason |
|---|---|
| Reddit commercial integration | External approval dependency |
| Live public replies | D13 and provider clearance |
| Complete social-network coverage | Separate commercial and reliability checks |
| Real subscription billing | Unvalidated payment and renewal assumptions |
| Pro team features | Smoke-test hypothesis |
| Business reporting | Smoke-test hypothesis |
| Monitor production release | Independent demand and access checks |
| Showcase publication | Consent, withdrawal and cache-removal work |
| Full retention and renewal cohorts | Requires elapsed calendar time |
| Sustained commercial-scale operation | Requires measured costs and production evidence |

## Submission integrity

The following are mandatory even under time pressure:

- Properly labelled Issues.
- One dedicated branch and PR per Issue.
- Explicit partial-work status where applicable.
- No bypassing the mandatory workflow check.
- No secrets in files or commit history.
- Finalized commits before **17 December 2026, 23:59 UTC+5**.
- Public repository URL submitted through the required Moodle `.txt` file.
- Defense deck and the three required supporting documents.

Do not claim completion of an incomplete acceptance criterion to simplify the submission.

---

# Implementation tasks and ownership

These are proposed work packages for future authorized execution. They are not newly created GitHub Issues.

| Priority | Work package | Owner | Acceptance evidence |
|---|---|---|---|
| P0 | Reconcile product decisions, experiments and economic assumptions | Product & Growth Lead | Review artifacts and documented cuts |
| P0 | Complete existing #31 landing work | Product & Growth Lead | Browser QA and honest disclosures |
| P0 | Hosted experiment and event integrity | Platform, SRE & Load Lead | HTTPS routes, accepted-event evidence, duplicate tests |
| P0 | OpenAPI contract and application architecture | Full-Stack & API Lead (fourth member) | Generated client, drift rejection |
| P0 | Discover stateful vertical slice | Full-Stack & API Lead (fourth member) | Database-backed case-8 replay and E2E |
| P0 | Approved product integrations | Full-Stack & API Lead (fourth member) | Provider authorization, controlled live evidence and deterministic mocks |
| P0 | Engineering execution graph | AI & Agent Systems Engineer | Persisted run, bounded retries and costs |
| P0 | Phone-triggered delivery | AI & Agent Systems Engineer | Phone request through verified DEV deployment |
| P0 | Infrastructure and observability | Platform, SRE & Load Lead | Live deployment, IaC, traces and dashboards |
| P0 | Load suite and chaos drills | Platform, SRE & Load Lead | Actual results, bottleneck evidence and postmortem |
| P1 | Publishing gateway | Full-Stack & API Lead (fourth member) | All D13 tests and source clearance |
| P1 | Segment M and G research | Product & Growth Lead | Separate evidence and study protocols |

Existing Issues should continue through their original branches and PRs. New work packages require separately scoped and labelled Issues owned by the responsible role.

## Proposed defense demonstration

The strongest single-feature demonstration is **one conversation, two histories**.

1. Open a product with verified facts.
2. Show the historical request requiring 15 accounts.
3. Show that capacity is supported while budget and volume remain unknown.
4. Record the founder's decision to wait.
5. Apply the first simulated history, where the buyer chose another tool.
6. Show that a repost produces no new interruption.
7. Apply the alternative history in an isolated scenario.
8. Show the budget and volume confirmation.
9. Demonstrate one return to the queue.
10. Reload and show that the decision persists without duplication.

If explicitly authorized and functioning, finish with requested draft generation.

This demonstrates persistent state, domain complexity, evidence grounding and control of repeated work in under two minutes. The remaining defense time can cover the engineering graph, production deployment and measured load results.

---

# Completion summary

| Review area | Outcome |
|---|---|
| Scope Challenge | Completed |
| Architecture alternatives | Two evaluated |
| Eight architecture red flags | Reviewed |
| Product data model | Proposed |
| OpenAPI surface | Proposed |
| Product integrations | Three primary candidates plus engineering messaging |
| D13 | Ten verification requirements mapped |
| D14.8 / DR45 | Corrected measurement design |
| Code quality | Boundaries, shared policies and obsolete checks identified |
| Testing | Unit, integration, contract, browser and AI evaluation plan |
| Failure registry | 30 failure modes |
| Load testing | Seven modeled workload tiers |
| Production readiness | Unverified |
| Owner approval | Pending |
| Implementation | Outside this read-only review |

**Release recommendation:** approve the proposed architecture for specification and implementation. Withhold approval for commercial source coverage, unrestricted AI processing, paid subscription launch and live public publishing.

# What was cut or changed

| Original plan | Recommended change | Reason |
|---|---|---|
| Strategy and landing as the principal deadline deliverables | Add a persistent Discover application | Course requires a running full-stack product |
| All integrations deferred | Permit three narrowly scoped, approved integrations | Required engineering evidence |
| Social-network sourcing as the initial integration dependency | Support authorized references and evaluate a controlled GitHub source | Avoid blocking all engineering on Reddit |
| Broad future card behavior | Introduce explicit state transitions and material versions | Prevent repeated and incorrect resurfacing |
| Policy-level AI fact checking | Use constrained generation and deterministic evidence rendering | Prevent unsupported factual statements |
| Success/failure publishing model | Add `UNKNOWN` and reconciliation | Prevent duplicate public actions |
| Canonical conversation as shared state for all modules | Give Showcase independent consent and placement records | Destination-specific permission |
| Unresolved composer navigation behavior | Preserve authenticated drafts by user and conversation | Prevent lost work |
| Landing GET access-log conversion | Require idempotent POST-based activation | Protect experiment integrity |
| Single local-only landing assumption | Separate local preview and hosted experiment profiles | Preserve both privacy and measurement |
| Immediate Pro and Business feature implications | Keep scale features as explicit price hypotheses | Avoid implementing unvalidated packages |
| Unspecified production topology | Adopt a modular monolith, worker, PostgreSQL and Redis | Reduce coordination and operating complexity |
| Messenger delivery deferred | Permit engineering phone operations independently | Mandatory course workflow |
| All engineering requirements implied achievable before deadline | Report demonstrated and missing requirements separately | Preserve submission credibility |
| Broad initial product investment | Concentrate on the stateful decision workflow | Strongest evidence and best demonstration |

# Proposed engineering decisions

1. **E1 — Architecture:** Build Discover as a modular monolith with one API, one worker and one authoritative PostgreSQL database.
2. **E2 — Contracts:** Maintain `docs/specs/openapi.yaml` in OpenAPI 3.1 as the single source of truth and reject contract drift in CI.
3. **E3 — V1 scope:** Deliver one product, authorized conversation intake, evidence-backed matching, persistent decisions and one-time resurfacing.
4. **E4 — Source access:** Require explicit independent permissions for searching, fetching, displaying, storing, AI processing and publishing.
5. **E5 — Initial source:** Evaluate an opt-in read-only GitHub App and permitted founder-supplied references without promising social-platform coverage.
6. **E6 — Identity:** Use managed authentication with server-side identity verification and workspace isolation.
7. **E7 — Conversation identity:** Maintain one opportunity per product and canonical conversation, with evidence-backed alias merging.
8. **E8 — Resurfacing:** Return an opportunity once per meaningful material version and reject stale or duplicate events.
9. **E9 — Fit:** Represent unsupported and unknown requirements explicitly and suppress recommendations with mandatory mismatches.
10. **E10 — Generation:** Generate only on explicit activation using approved evidence and constrained output validated internally.
11. **E11 — Composer:** Preserve authenticated drafts per user and conversation, with revision checking and visible conflict handling.
12. **E12 — Publishing:** Enforce D13 through a single publication gateway with an explicit uncertain-outcome state and no blind retries.
13. **E13 — Queue reliability:** Use a transactional PostgreSQL outbox and idempotent Redis-backed workers.
14. **E14 — Monitor:** Reuse conversation observations while maintaining independent mention visibility and review rules.
15. **E15 — Showcase:** Store destination-specific consent separately and support immediate controlled withdrawal.
16. **E16 — Experiment:** Measure Reserve and Continue through validated, deduplicated first-party POST submissions supporting native no-JavaScript forms.
17. **E17 — Metrics:** Preserve the frozen D14.4 Starter-first metric and report pricing exposure as unavailable where it cannot be measured.
18. **E18 — Pricing:** Use the $10.35 renewal contribution as the conservative planning scenario and measure actual operator and provider costs separately.
19. **E19 — Automation:** Deploy a persisted, budget-limited engineering graph with phone text intake, automatic DEV delivery and human production approval.
20. **E20 — Infrastructure:** Use compliant `.kz` hosting, Kubernetes, IaC, pooled PostgreSQL, Redis and end-to-end OpenTelemetry.
21. **E21 — Verification:** Require deterministic provider contracts, state-machine regression tests, D13 coverage, browser E2E and grounded AI evaluations.
22. **E22 — Load:** Execute seven progressive hybrid browser/protocol tiers with explicit concurrency assumptions and measured before-and-after bottleneck evidence.
23. **E23 — Delivery:** Prioritize the stateful Discover demonstration and disclose every unmet course requirement accurately.

# Items requiring the owner

1. **Scope:** Approve starting the full-stack Discover implementation and narrowly authorized integrations before the concierge pilot.
2. **Team ownership:** Assign the missing full-stack and API responsibility and confirm the team's eligibility with the instructor.
3. **Infrastructure spending:** Approve the domain, hosting, database, observability and load-generator budget.
4. **Service registrations:** Approve the Google identity project, GitHub App, Telegram bot and any required provider accounts.
5. **AI spending:** Approve a specific model, maximum budget and permitted categories of submitted information.
6. **Source rights:** Obtain written commercial permissions and review content-processing, deletion and publishing obligations before enabling affected providers.
7. **Hosting and privacy:** Confirm Kazakhstan hosting, personal-data storage and cross-border processing obligations with appropriate professional guidance.
8. **Publishing and outreach:** Approve the hosted experiment and each recruitment message under D14.5, independently of any live product publishing.
9. **Pilot and pricing:** Decide whether to authorize the five-founder pilot, the price after failed payment validation, the Monitor and Showcase thresholds and the D11 revision time box.
10. **Course interpretation:** Obtain the instructor's ruling on the complaint-study comparator, the proposed initial conversation source and the meaning of the 100K load tier.
