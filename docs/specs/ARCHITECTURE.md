# Discover V1 architecture

The React app and its shared design system are built into static assets. Discover's Python HTTP server serves the app and same-origin JSON API. The [OpenAPI 3.1 contract](openapi.yaml) covers the API and database readiness probe. Browser routes such as `/signup` and `/billing/plans` serve the SPA.

## Deployment and ownership

```mermaid
flowchart LR
    Visitor --> Edge["HTTPS edge"]
    Edge --> Landing["Pilot landing"]
    Edge --> Web["Discover and React app"]
    Web --> Pool["PgBouncer in production"]
    Pool --> DB["PostgreSQL"]
    Web --> Queue["SQS collection queue"]
    Queue --> Worker["Discover collection worker"]
    Worker --> Pool
    Worker --> Sources["Configured discussion sources"]
    Web --> Integrations["Resend, OpenRouter, Polar"]
    Web --> Collector["ADOT collector"]
    Worker --> Logs["CloudWatch Logs"]
    Collector --> AWS["CloudWatch and X-Ray"]
```

- The Full-Stack & API Lead owns the application contract, migrations and account-scoped stores. The Platform, SRE & Load Lead owns the deployment, queue, data service, secrets and telemetry. The Product & Growth Lead owns V1 scope and release experiments.
- The AWS configuration under [infra](../../infra) defines environment-specific routing, storage and credentials. Production uses PostgreSQL through PgBouncer and SQS where enabled. The web service and worker run as containers in ECS. Local development defaults to SQLite and an in-process refresh path. See [operations](../../infra/README.md) for deployment and recovery.
- The OpenTelemetry application exporter can send traces to the AWS Distro for OpenTelemetry (ADOT) collector. Infrastructure configuration defines log and metrics destinations and access to the CloudWatch dashboard.

## Request and collection flow

1. Sign-up and sign-in set the `eb_session` cookie. Email verification is configurable and, when enabled, blocks Discover and billing for pending accounts. The server resolves the store from the session's account ID. It scopes feed and decision queries with that ID and does not accept an account ID in those request bodies.
2. Product setup saves the current product and phrases. Confirmed profiles provide versioned facts. The server enqueues a collection job when SQS is configured. A queue submission failure returns HTTP 503 after saving the setup. Retrying can request collection again.
3. The worker reads the configured sources and persists results. Source failures can retain the previous items and surface a stale or unavailable state. Fit matching uses confirmed facts and can expose an unchecked state while a result is unavailable. The recorded fit eval exercises parsing and scoring offline.
4. Decisions persist by account, product and item. The feed joins the most recent decision for each item. See [the data model](DATA_MODEL.md) for the history and retry behavior.
5. Profile and reply drafts depend on OpenRouter configuration. A profile draft can return a successful response with no draft. Reply generation returns an explicit error when disabled, rate-limited or unavailable. A founder reviews profile drafts and manually sends replies.
6. Resend sends verification codes. If sending on signup fails, the account can still be created and can request another code. Polar checkout is configuration-dependent and invoices are scoped to the session account. Billing reads can return a successful response carrying a provider error.

## Verification boundaries and open choices

The API inventory check detects added and removed HTTP method/path pairs. Schema validation checks the OpenAPI document and the application build checks the TypeScript client. Local SQLite tests and recorded model responses cover deterministic behavior. PostgreSQL integration tests require an isolated database. Deployed reachability, source access, model quality, mail delivery, billing completion and load capacity require separate evidence.

The [PRD](PRD.md) tracks V1 choices. Source coverage depends on integration access and budgets. Fit matching and billing configuration are deployment choices. Paid conversion and sustained capacity need direct measurements. See the [load testing report](../load-testing/REPORT.md) for measured and pending cells.
