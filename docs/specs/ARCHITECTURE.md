# Discover V1 architecture

The React app and its shared design system are built into static assets. Discover's Python HTTP server serves the app and same-origin JSON API. The [OpenAPI 3.1 contract](openapi.yaml) covers the API and database readiness probe. Browser routes such as `/signup` and `/billing/plans` serve the SPA.

## Deployment and ownership

```mermaid
flowchart LR
    Visitor --> Proxy["nginx (TLS 1.2/1.3, rate limits)"]
    Proxy --> Landing["Static price preview (/)"]
    Proxy --> Web["Discover API + React app (127.0.0.1:8767)"]
    Web --> DB[("PostgreSQL 17 (127.0.0.1:5432)")]
    Web --> Sources["Free sources (HN, Stack Exchange, Lemmy)"]
    Web --> Integrations["Resend, OpenRouter"]
    Certbot["certbot (12 h renew)"] --> Proxy
    Backup["backup.py (daily timer)"] --> DB
    Backup --> S3[("S3 encrypted backup bucket")]
    Backup --> Monitor["External uptime & heartbeat monitor"]
```

- The Full-Stack & API Lead owns the application contract, migrations and account-scoped stores. The Platform, SRE & Load Lead owns the single-server deployment, backups, DNS and monitoring. The Product & Growth Lead owns V1 scope and release experiments.
- Production runs on one AWS Lightsail instance (`ubuntu_24_04`, `small_3_1`, Mumbai `ap-south-1`) via Docker Compose in `infra/server/compose.yaml`, with `postgres`, `app`, `proxy` (nginx) and `certbot`. See [server.md](../infra/server.md) for provisioning, release, backup and restore. Without `QUEUE_URL`, the app refreshes feeds in-process on save and every 15 minutes; there is no queue, worker container, PgBouncer, SQS, Reddit/social scraper or payment integration enabled on the server. Local development defaults to SQLite.
- Optional AWS support (SQS queue worker, Secrets Manager, ADOT/OpenTelemetry export) remains in the codebase for compatibility but is switched off on the single server. Logs on the server go to `journald`, capped at 500 MB and 14 days.

## Request and collection flow

1. Sign-up and sign-in set the `eb_session` cookie. Email verification is configurable and, when enabled, blocks Discover and billing for pending accounts. The server resolves the store from the session's account ID. It scopes feed and decision queries with that ID and does not accept an account ID in those request bodies.
2. Product setup saves the current product and phrases. Confirmed profiles provide versioned facts. The server enqueues a collection job when SQS is configured. A queue submission failure returns HTTP 503 after saving the setup. Retrying can request collection again.
3. The worker reads the configured sources and persists results. Source failures can retain the previous items and surface a stale or unavailable state. Fit matching uses confirmed facts and can expose an unchecked state while a result is unavailable. The recorded fit eval exercises parsing and scoring offline.
4. Decisions persist by account, product and item. The feed joins the most recent decision for each item. See [the data model](DATA_MODEL.md) for the history and retry behavior.
5. Profile and reply drafts depend on OpenRouter configuration. A profile draft can return a successful response with no draft. Reply generation returns an explicit error when disabled, rate-limited or unavailable. A founder reviews profile drafts and manually sends replies.
6. Resend sends verification codes. If sending on signup fails, the account can still be created and can request another code. Polar checkout is configuration-dependent and invoices are scoped to the session account. Billing reads can return a successful response carrying a provider error.

## Paid access and the free check (#298)

Decisions: [ADR 0014](../adr/0014-paid-access-synced-from-polar.md) (access record), [ADR 0013](../adr/0013-free-check-separate-backfill.md) (free check) and [ADR 0020](../adr/0020-free-check-partial-results.md) (partial results and page retries). Every web and worker process must share the switch `EB_PAYMENTS=1`. It is off by default, and while it is off the mode is `open` and all existing paths are unchanged.

```mermaid
stateDiagram-v2
    [*] --> none
    none --> creating: claim (new token)
    creating --> open: session returned
    creating --> none: definite failure, no earlier ambiguity
    creating --> uncertain: ambiguous failure or lease expired
    uncertain --> open: retry inside window returns session
    uncertain --> none: lifetime plus 10 min elapsed
    open --> none: session expired or failed
    open --> completed: Polar succeeded or confirmed
    completed --> none: access synced
```

- **Access gate.** `discover/access.py` gives each account one mode: `open` (switch off), `active` (Polar reports a trial or plan whose access end has not passed) or `restricted`. The server reads the mode for decisions, AI drafts, product and profile saves and every polling path. The browser only displays it. The record is written only by sync from the Polar API: on `GET /api/billing` (at most every 3 s per account), on `GET /api/access` (every 60 s, or 3 s while a checkout is pending), by forced sync after a verified webhook, and by a 15-minute reconcile job. A webhook body is never applied. If Polar is down when `access_until` passes, reconcile extends access by an hour and logs `billing_sync_failed`. A Polar error never grants access.
- **Frozen feed.** In restricted mode the feed stays readable. Decisions and drafts outside the current free-check result return 403 `frozen`. Product and profile saves keep the existing feed (`reset=False`) and start no collection. Collectors skip accounts that are not entitled. The first sync that sees access enqueues one refresh.
- **Free check.** A restricted account with a profile can start one check in a background thread of the web process (at most 2 at a time). It snapshots the phrases and description once, then backfills the last 30 days from every configured source. Reddit uses the read-only `reddit_window` over the shared daily Monid budget, with no watermarks and no writes to the collected tables. Failed Monid pages and social search terms are retried up to 2 more times (waiting 2 s and 5 s), with no retry for `budget` or `key` failures or within 3 minutes of the stale timeout; each try is metered against the shared daily budget. A Reddit channel that still fails is recorded and skipped so completed channels are kept, and Reddit fails only when every channel fails. Free sources get one whole-collector retry, while Monid sources get none. Sources that still fail are recorded and the check continues with the completed ones. The attempt fails only when no source completes (`source`) or when scoring cannot run (`scoring`), without being counted. On success, `sources` lists completed sources and `failed_sources` lists failed ones (empty when all complete); `free_check_finished` emits `failed_sources` and `failed_channels` on done and failed attempts, including when every Reddit channel failed. The check scores at most 60 candidates with the fit check and stores the top 20 apart from the polled feed. The outcome is `offer` at 3 or more posts of 70% or higher, otherwise `quiet`. One rerun is allowed after a description or phrase change, and a third check is refused. Three AI drafts are reserved per result before the model call and refunded on a model failure.
- **Checkout.** One session per account lists both plans. An open session is reused with its product switched. An eligible account gets a 7-day trial that requires a payment method, and an ineligible one is charged at once. Create requests carry an idempotency key, and ambiguous outcomes are resolved only by Polar or by waiting out the maximum session lifetime (state machine above). While unresolved, or while a payment return is being confirmed, the routes answer 409 `pending` and the plan buttons stay disabled. The measured constants are `CHECKOUT_MAX_LIFETIME` (24 h) and `POLAR_IDEMPOTENCY_WINDOW` (0: Polar does not honor the key on checkout creation, so replay stays disabled).
- **Trial reminder.** A job in the 15-minute loop emails once per trialing subscription, up to 48 hours before `trial_end`. A database lease claims each row. It revalidates against Polar before every attempt, and a cancelled or changed trial is skipped. Retries reuse one Resend idempotency key and stop blind retries at 23 hours. After that, Resend's listing decides between `sent` and a new key. If the listing cannot decide, the alert `trial_reminder_uncertain` is raised.

## Verification boundaries and open choices

The API inventory check detects added and removed HTTP method/path pairs. Schema validation checks the OpenAPI document and the application build checks the TypeScript client. Local SQLite tests and recorded model responses cover deterministic behavior. PostgreSQL integration tests require an isolated database. Deployed reachability, source access, model quality, mail delivery, billing completion and load capacity require separate evidence. For #298, the Polar sandbox behavior (trial fields with a required card, immediate charge after a prior trial, product switching, restricted mode after revocation, the 24-hour session lifetime and the absence of idempotent replay on checkout creation; for #308, that the checkout list's `external_customer_id` filter misses sessions without a Polar customer, so lost sessions are found by walking the list newest first) and PostgreSQL 17 (migrations 0001 to 0006 and the full discover suite) were verified live on 20 December 2026. The webhook customer reference field locations were verified on real sandbox deliveries on 20 December 2026 (#314), which also showed that `whsec_` webhook secrets are rejected (#328). Resend listing permissions with the `Idempotency-Key` header on a real send, and the real cost of one completed free check against the $0.10 estimate (#330), are not yet verified.

The [PRD](PRD.md) tracks V1 choices. Source coverage depends on integration access and budgets. Fit matching and billing configuration are deployment choices. Live verification on the single Lightsail server is pending (see [server.md](../infra/server.md#live-criteria-checklist)). Paid conversion and sustained capacity need direct measurements. See the [load testing report](../load-testing/REPORT.md) for historical measured and pending cells.
