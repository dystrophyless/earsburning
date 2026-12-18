# earsburning

earsburning helps founders find public discussions where people are already asking for a product like theirs. **Discover** brings those requests into an account-scoped feed. Founders review the source and decide whether and how to answer.

## Deployments

| Service | Address |
| --- | --- |
| Landing | [earsburning.app](https://earsburning.app/) |
| Production app | [app.earsburning.app](https://app.earsburning.app/) |
| Production API | [api.earsburning.app](https://api.earsburning.app/) |
| Development app | [dev.earsburning.app](https://dev.earsburning.app/) |
| Observability | [obs.earsburning.app](https://obs.earsburning.app/) opens the CloudWatch dashboard through AWS sign-in |

The app supports emailed sign-up codes, product profiles, feed decisions, brand signals and billing. Configure discussion sources and provider integrations per environment.

## Quickstart

Requires Python 3.11+ and Node 22. Build the app, then run Discover with local SQLite storage.

```sh
(cd design-system && npm ci)
(cd app && npm ci && npm run build)
python -m discover --auth --sources hn,stackexchange,lemmy
```

Open [the local app](http://127.0.0.1:8767/), sign up and set up a product. For verification emails, add `--verify-email` and export `RESEND_API_KEY` and `EB_MAIL_FROM`. The [environment example](.env.example) lists configurable settings. See the [Discover guide](discover/README.md) for configuration details.

```sh
python -B -m unittest discover -s discover -p "test_*.py"
python -B -m unittest discover -s orchestrator -t .
python -B -m discover.fit_eval
ruff check --isolated orchestrator discover docs/specs/check_openapi.py
(cd app && npm run typecheck && npm test)
```

## Architecture

The Python Discover service serves the React app and its same-origin JSON API. In AWS, Discover stores account data and feed state in PostgreSQL, uses SQS to dispatch collection work, and sends telemetry through the AWS Distro for OpenTelemetry (ADOT) collector. Local mode uses SQLite and can refresh feeds without SQS.

| Area | Where |
| --- | --- |
| Architecture and persistence | [Architecture](docs/specs/ARCHITECTURE.md), [Data model](docs/specs/DATA_MODEL.md) |
| API contract | [OpenAPI 3.1](docs/specs/openapi.yaml) |
| Infrastructure and operations | [Infrastructure](infra), [Operations](docs/infra) |
| Performance verification | [Load testing report](docs/load-testing/REPORT.md) |
| Product research and requirements | [Research](docs/product), [PRD](docs/specs/PRD.md) |
| Agent process and contributions | [Agent process](docs/agents), [Contributing](CONTRIBUTING.md) |
