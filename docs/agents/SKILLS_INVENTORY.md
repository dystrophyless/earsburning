# earsburning skill inventory

Count each framework once, regardless of entry points. A distinct MCP integration is eligible once. Keep setup checks separate from evidence that a tool improved a deliverable. There is no numerical target. Select only the tool needed for the current task.

## External frameworks and tools

| Integration | Use when | Evidence and limits |
|---|---|---|
| [gstack v1.110.3.0](https://github.com/garrytan/gstack/tree/be20e6f4fc329c3b0be59cb9243e42aad029c3fc) | A product assumption, design or plan needs a focused review | [Demand study](../product/office-hours.md), [scope decisions](https://github.com/dystrophyless/earsburning/pull/32), [design and engineering](https://github.com/dystrophyless/earsburning/pull/33). Four reviews in one framework. |
| [Serena](MCP.md) | Navigate symbols in a known area | Project activation during #37. Local server discovery checked separately. |
| [Semble](MCP.md) | Locate an implementation from a description | Located the backend for #37. Local server discovery checked separately. |
| [Context7](MCP.md) | Current library behavior is material to the task | Local server discovery only. No documentation query claimed. |

Run [the checkout setup](BB.md) once. The [skill lock](../../scripts/skills-lock.json) and [local guide](LOCAL_SKILLS.md) describe the selected files. The [MCP guide](MCP.md) lists versions, setup and smoke tests. No global skill pack is required. Avoid loading full frameworks into role prompts.

## Focused GitHub skills

Each skill is pinned by commit in the [skill lock](../../scripts/skills-lock.json). Their text was read as data and applied as a checklist. Nothing from them runs in CI.

| Skill and pinned source | Applied to | Artifact |
|---|---|---|
| [owasp-top-10](https://github.com/droxey/skills/blob/fa8b79dcb83b41f7a01b4d805f4096c0d9a5350b/owasp-top-10/SKILL.md) | `discover/` and `app/` | [Audit result](#owasp-audit-result) |
| [secrets-scanner](https://github.com/cwinvestments/memstack/blob/b88be5919226a99540736beb1b2949f3f685206b/skills/security/secrets-scanner/SKILL.md) | Working tree, `.gitignore`, `.env.example`, history | [Guard result](#secret-guard-result) |
| [k6-load-test](https://github.com/grafana/xk6-subcommand-agent/blob/4eba7fe3da6e4806f420afc54216b0a8175cf636/agents/skills/k6-load-test/SKILL.md) | [`loadtest/`](../../loadtest/README.md) | [Review result](#k6-review-result) |

The repository has no `openapi.yaml`, so the contract-check option was not used.

### OWASP audit result

Static review of `discover/*.py` and `app/src` by the OWASP categories, with dynamic probes for the same classes in the [red-team report](redteam-report.md).

| Check | Result |
|---|---|
| Access control (IDOR) | Every route resolves the account from the server-side session. Twelve access-control probes found no leak. |
| Sessions and cookies | Cookie `eb_session` is `HttpOnly; SameSite=Strict`, `Secure` only behind `--secure-cookies`. Tokens are stored as SHA-256 hashes. 7-day lifetime. |
| Passwords | PBKDF2-SHA256, constant-time compare, dummy hash for unknown emails. |
| SQL injection | Request values are always bound parameters. F-string SQL (`fit_cache._KEY`, `reddit_collect._add_column`, `reddit_sources`) interpolates only internal constants. |
| XSS | The only `dangerouslySetInnerHTML` uses (`app/src/screens/Billing.tsx`) take static artwork. API responses are `application/json` with `nosniff` and a CSP. |
| SSRF | `discover/pages.py` allows only public http(s) addresses and checks every redirect. It resolves the host once to check and again to fetch, which leaves a DNS-rebinding window (not exercised). |
| Rate limits | Findings RT-1 to RT-3 in the red-team report: non-atomic login lock, unthrottled signup, lock-out of a known email. |

### Secret guard result

| Check | Result |
|---|---|
| History and tree | `gitleaks detect` 8.30.1: 666 commits scanned, no leaks. |
| Tracked files | No tracked `.env*`, `.pem`, `.key`, `id_rsa` or credentials file. No AWS, OpenAI-style, GitHub, Slack or private-key patterns in tracked text. |
| History of added files | No `.env`, `.pem`, `.key` or `.sqlite` file was ever added. |
| `.gitignore` | Ignores `.env*`, `*.sqlite3*` and `/.runs/`. |
| `.env.example` | None exists. The ignore rule `.env*` would also hide one, so a template needs `!.env.example`. Not changed here. |

### k6 review result

`bash loadtest/run.sh` needs Docker and a fixture, and k6 is not installed on this machine, so no k6 run was made and none is claimed. The pinned skill was applied as a review checklist to [`protocol.js`](../../loadtest/protocol.js) and [`browser.js`](../../loadtest/browser.js): they use scenarios with `ramping-arrival-rate` and `constant-vus`, tagged requests, `check()` per call and thresholds (`http_req_failed` under 5 percent with `abortOnFail`, protocol p95 under 2 s, browser LCP, FCP and INP). `node loadtest/preflight.mjs` for tier 1K ran with exit 0: `0.10 sessions/s, 0.74 protocol RPS, 8 protocol + 1 browser VUs`, reserved $0.00 of $30.

## 3 Custom skills

| Skill | Enforced operation | Evidence |
|---|---|---|
| [eb-groom-issue](../../.agents/skills/eb-groom-issue/SKILL.md) | Validate PM output and retain each original checkbox | [Graph](../../orchestrator/graph.py) and [helper tests](../../orchestrator/test_skills.py) |
| [eb-qa-evidence](../../.agents/skills/eb-qa-evidence/SKILL.md) | Check criterion coverage, tested digest and command exits | [Retry trace](offline-trace.json) and [helper tests](../../orchestrator/test_skills.py) |
| [eb-workflow](../../.bb/skills/eb-workflow/SKILL.md) | Make a chat session the orchestrator of [the role process](PROCESS.md) | [Routing tests](../../orchestrator/test_bb.py) and [scope of live checks](BB.md) |

The first two skills have Python validators ([groom](../../.agents/skills/eb-groom-issue/scripts/check.py), [QA](../../.agents/skills/eb-qa-evidence/scripts/check.py)) that run even when a client has no skill discovery. The bb skill turns a feature request in chat into the role process. The legacy Python dispatcher enforces routing and transitions in code.

## Red-team skill

| Skill | Enforced operation | Evidence |
|---|---|---|
| [eb-redteam-qa](../../.agents/skills/eb-redteam-qa/SKILL.md) | Probe a PR head for IDOR, SQLi, XSS, races and rate-limit bypass, then validate the report | [Validator](../../.agents/skills/eb-redteam-qa/scripts/check.py), [tests](../../orchestrator/test_redteam.py) and [PR #240 report](redteam-report.md) |

The skill is separate from the three above. Its probe harness ran on the head of PR #240, found 3 pre-existing weaknesses and posted the report as a PR comment.
