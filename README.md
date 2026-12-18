# earsburning

earsburning helps founders find people who are already asking for a product like theirs. **Discover**, the first module, searches public discussions for a founder's phrases and shows the requests in one feed, so the founder can decide which ones to answer.

## Current state

- Sign-up with email and password, confirmed by a one-time code sent through Resend.
- Each account keeps its own product, search phrases, feed and decisions.
- Live sources: Hacker News (Ask HN), Stack Exchange (Software Recommendations) and Lemmy. A replaceable Reddit module parses Reddit pages; live Reddit retrieval is not enabled because Reddit refuses anonymous automated access.
- The earsburning app ([app/](app/README.md)): sign-in, sign-up with the emailed code and a sidebar with Feed, Product and Settings. Skip and Mark as replied are saved per post; settings change the password and the theme.
- Dated product facts per product; undocumented capabilities stay unknown.

## Quickstart

Requires Python 3.11+ and Node 22 to build the app once.

```sh
(cd design-system && npm ci)
(cd app && npm ci && npm run build)
python -m discover --auth --sources hn,stackexchange,lemmy
```

Open http://127.0.0.1:8767/, sign up, enter a product name and search phrases, and wait for the feed. To require an email code, add `--verify-email` and set `RESEND_API_KEY` and `EB_MAIL_FROM` in the environment (see [discover/README.md](discover/README.md)).

Run the tests:

```sh
python -B -m unittest discover -s discover -p "test_*.py"
python -B -m unittest discover -s orchestrator -t .
ruff check --isolated orchestrator discover
```

## Architecture

```mermaid
flowchart LR
    Browser["earsburning app (app/, React)"] -->|HTTPS JSON API| Server["Discover server (discover/__main__.py)"]
    Server --> Auth["Sign-in and sessions (auth.py, verify.py)"]
    Auth --> Mail["Resend (mailer.py)"]
    Server --> Store["Account-scoped store (feed.py, facts.py) on SQLite"]
    Server --> Sources["Sources: HN, Stack Exchange, Lemmy, Reddit parser"]
    Sources --> Store
```

Features are delivered by [a multi-agent process](docs/agents/PROCESS.md). The chat session orchestrates role threads. Every change starts from a labeled GitHub Issue and ends in one pull request.

```mermaid
flowchart LR
    Intake["Owner intent"] --> PM["Planner: questions, spec, plan, tasks"]
    PM --> Review["Engineering and consistency review"]
    Review --> Dev["Dev in an isolated worktree"]
    Dev --> QA["Checks and QA"]
    QA -->|fail within budget| Dev
    QA -->|pass| PR["Pull request with evidence"]
    PR -->|human approval| Main["main"]
```

## Project documents

| Area | Where |
| --- | --- |
| Product validation, interviews, pricing | [docs/product](docs/product) |
| Specifications and decisions | [docs/specs](docs/specs), [docs/adr](docs/adr) |
| Agent process, orchestrator and skills | [AGENTS.md](AGENTS.md), [docs/agents](docs/agents), [orchestrator](orchestrator) |
| Infrastructure and operations | [infra](infra), [docs/infra](docs/infra) |
| Contribution workflow | [CONTRIBUTING.md](CONTRIBUTING.md) |
