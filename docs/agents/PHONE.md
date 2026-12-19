# Mobile intake and incident adapter

This is an opt-in adapter for Issue #37. Offline fixtures exercise the interfaces. Live phone, deployment, production alert timing and model accuracy still require separate evidence.

## Quick start

### Prerequisites

- Python 3.11 or newer and a clean checkout of the repository on the runner.
- One dedicated Telegram bot with no other poller or webhook, and your private numeric Telegram ID.
- A private, durable state directory outside Git.
- Both the GitHub API account and the SSH transport account must be the authorized AI workflow account accepted by the standing DEV gate. Phone runs require SSH. The product HTTPS transport is unsupported.
- A trusted HTTPS DEV preview origin. Its deployment is owned by the Platform, SRE & Load Lead.

### Secrets and environment

Inject these from a secret store. Never commit them.

| Variable | Purpose |
| --- | --- |
| `EB_TELEGRAM_TOKEN` | Bot token. |
| `EB_TELEGRAM_OWNER_ID` | Your positive Telegram ID. |
| `EB_TELEGRAM_CHAT_ID` | The same positive ID as the owner. |
| `EB_AGENT_LOGIN` | The authorized AI workflow account. |
| `EB_AGENT_IDENT` | Verified Git author and committer identity for that account in Git's `name <email>` format. |
| `GH_TOKEN` | Token for that account, scoped to this process. |
| `EB_CHECK_IMAGE` | The verification image already available in local Docker. |
| `EB_DEV_URL` | Trusted HTTPS DEV preview origin. |
| `OPENROUTER_API_KEY` | Optional. Needed only for voice requests. |
| `EB_REPOSITORY` | Only on forks. [Sets the target repository](DELIVERY.md#choosing-the-repository). |

### Preflight

The listener checks these prerequisites at startup before polling and again before each Issue is created. Baseline verification runs at startup only. Preflight makes no agent calls or GitHub writes.

1. `EB_CHECK_IMAGE` is set and the image exists locally.
2. Docker and Gitleaks are on `PATH`.
3. The role catalog is available in bb mode, or the Claude CLI is available in live mode.
4. The agent commit identity is set.
5. The authenticated GitHub API account matches the authorized AI workflow account.
6. The SSH transport account matches the same authorized AI workflow account.
7. The runner checkout is clean. A dirty runner checkout also stops Intake in bb mode.
8. Baseline verification passes on the current `main` revision.

A startup failure names the failed check and stops before polling. A failed recheck sends one fixed reply naming the check, records `preflight_failed` and creates no Issue.

### Start the listener

```sh
python -m orchestrator phone
```

With no options the run limits are 1,000,000 tokens and $5 per run. See [Phone run limits](#phone-run-limits) for the other defaults and the override options. Polling starts only when all settings are valid. Keep the terminal or service running while you use the bot.

Private diagnostics go to stderr and `.runs/diagnostics.log` in the listener's private state directory outside Git. Records use a fixed vocabulary for the operation, reason, error type and any GitHub error label, along with the timestamp and applicable HTTP status. Keep both outputs private. The log is owner-only and capped at 1 MiB. If owner-only access cannot be ensured, diagnostics go to stderr only.

### Your first request

- **Text:** send one plain-language message to the bot, at most 1,500 characters, for example “Покажи результаты QA в отчёте.” No command is needed.
- **Voice:** record up to 5 MiB. This needs `OPENROUTER_API_KEY`. The listener transcribes the audio and treats the transcript like typed text.

Never include confidential details. Everything you send except `/budget` goes to Intake, and an approved request becomes a public Issue.
Use short commit SHAs in requests. A full SHA can trigger the [public-text check](#public-text).

### What each reply means

- **A question.** Intake needs more information. Answer it. No Issue exists yet.
- **A split request.** The request is too large or changes infrastructure. The fixed stop message shows `Reason: request_too_large`. Send a smaller request. No Issue exists.
- **A rejection.** Intake declined the request and the reply gives its reason in plain text. It has no reason code line. No Issue exists.
- **Request accepted, Intake passed with the Issue link, planning, development and QA started.** Progress messages for the run.
- **One final reply.** It contains the preview URL, the PR link, a fixed test verdict and the budget breakdown. It is sent only after the DEV deployment of the PR's current head is verified.
- **“DEV deployment pending.”** QA passed but the deployment is not verified yet. See [DEV deployment pending](#dev-deployment-pending).
- **“Stopped at …” or “Stopped: …”.** The run ended. See [Stop messages and reason codes](#stop-messages-and-reason-codes).

### `/budget`

Send exactly `/budget` to see the tokens and dollars per stage for the latest phone-created Issue. See [Budget command](#budget-command).

### Stop the listener

Press Ctrl+C or stop the service. Stop it when the authorized experiment ends. A pending request resumes on the next start with the same bot, owner, repository, mode and limits. Never clear `receipts` to force a replay.

To resume the run for a stuck receipt after the environment is fixed, inspect the receipt and the Issue body marker `phone-update-<id>` first. Once you confirm the existing Issue and run, use `python -m orchestrator resume ISSUE` with its Issue number. See [Failure recovery](#failure-recovery).

## Phone run limits

| Setting | Option | Default |
| --- | --- | --- |
| Tokens per run | `--tokens` | 1,000,000 |
| Dollars per run | `--usd` | $5 |
| Per-turn minimum tokens | `--turn-tokens` | 25,000 |
| Per-turn minimum dollars | `--turn-usd` | $0.25 |
| Uncapped turn maximum tokens | `--turn-max-tokens` | 250,000 |
| Uncapped turn maximum dollars | `--turn-max-usd` | $1.00 |

Each option overrides its default independently.

- **Per-turn minimum.** Before each agent turn the graph refuses to start when the remaining allowance is below the minimum, in either tokens or dollars. The run ends `budget_exhausted` and the agent is not called.
- **Spend cap.** If the provider supports a per-call spend cap, each call gets a cap no higher than the remaining allowance.
- **Uncapped turn maximum.** If the provider has no per-call cap, a turn starts only when the remaining allowance covers the maximum for one full turn. Otherwise the run ends `budget_exhausted`.
- **Valid values.** Turn values may not exceed the run limits. With the defaults, the smallest valid run limits are `--usd 1` and `--tokens 250000`, unless you lower the turn options too. Zero, negative, `nan`, `inf` and non-numeric values are also invalid. Startup rejects all of them with an error and polling never starts.
- **Overruns.** A turn that reports more spend than the remaining allowance ends the run `budget_exhausted`. Its output is discarded and the stage is not retried. The trace and the Telegram stop message report the real tokens and dollars.

All figures are planning estimates from the recorded rate.

## Compact planning and request size

Phone runs use a compact PM mode.

- At most 3 task cards, each with a short goal. Every acceptance criterion stays verbatim.
- One repair request for each malformed PM reply. A second malformed reply stops the run with `malformed_reply`.
- At most 2 full PM passes. After the second failed pass the run stops with `retry_limit`.

Intake asks the owner to split a request that needs more than about three task cards. It also asks the owner to split or move a request that changes infrastructure: cloud resources, DNS, deployment workflows or secrets. In both cases no Issue is created and the PM spends nothing. A short request within the rule passes Intake unchanged.

## Private Intake before Issue creation

On a fork, [set the target repository](DELIVERY.md#choosing-the-repository) with `EB_REPOSITORY` before starting the listener. The adapter checks the fetch and push URLs of the runner's `origin` before polling and before each Issue creation. Use the fork's own bot and credentials. An unset target expects the original repository.

Use one dedicated Telegram bot, one polling process and one private, durable state directory per bot. Do not use a bot with another poller or webhook. Inject `EB_TELEGRAM_TOKEN`, `EB_TELEGRAM_OWNER_ID` and `EB_TELEGRAM_CHAT_ID` from a secret store. The last two must be the same positive Telegram ID.

Set the required `EB_AGENT_LOGIN` in the trusted runner environment to the authorized AI workflow account. Scope its `GH_TOKEN` to this process. Preflight checks the GitHub API account and the SSH transport account against the standing DEV gate. The adapter verifies the returned Issue author before starting the graph. Keep secrets out of agent and test subprocesses. Set `EB_DEV_URL` to the trusted HTTPS preview origin.

Start the [phone listener](GRAPH.md#operator-guide) only with authorization to spend the configured budget and publish approved requests. Use a clean runner checkout for bb. The listener ignores forwards, bots, other accounts and groups. **Every owner text or voice message in this private chat goes to Intake after validation, except the exact text `/budget` ([see below](#budget-command)).** Write or dictate a public AI workflow request in plain language, for example “Покажи результаты QA в отчёте.” No command or separator is required. Keep each message within 1,500 plain characters. Never include confidential details. Pattern checks cannot identify every secret.

The listener uses the graph's configured Intake role before creating an Issue. It checks the reply for sensitive content before sending or publishing it.

- On rejection, the owner receives the reason in chat. No Issue is created.
- On clarification, answer the question by text or voice. The next valid message continues the conversation, even after a restart. The initial request and up to two answers share three Intake calls. If the third call still needs clarification, the listener ends the request without an Issue.
- On approval, **the owner's request and answers plus the Intake summary become public** in one Issue labeled `phone-triggered` and `ai-agent`. The graph starts at PM, which writes the testable checklist. The run trace includes each Intake call and the approved summary. Intake and subsequent stages share the same token and dollar limits. Production still requires human approval.

The synchronous callback accepts the Issue number and the approved Intake state and events. Its result can include `stage`, `pr_url`, `dev_url`, `tokens`, `cost_usd` and `summary`. The reply accepts a repository PR URL, the configured DEV origin and a fixed test verdict such as `QA PASS` or `8 passed, 0 failed`. No raw findings are forwarded. When `EB_DEV_URL` is configured, the CLI rechecks pending previews between Telegram polls and sends a preview only when it verifies the deployment for the PR head. A failed or stale recheck needs operator review. Stop the listener when the authorized experiment ends.

### Public text

Ordinary technical wording passes the public-text check. It accepts Issue references such as `#266`, double quotes, backticks, square brackets, HTTPS URLs without credentials, @mentions, identifiers of 28 or more characters, numbers of six or more digits, the word “token” in prose and the voice transcript marker `[sound effect]`. Keep each message within the 1,500-character limit.

The check blocks GitHub tokens, `sk-` API keys, AWS access key IDs, Telegram bot tokens, assignments of a key, token, password or secret value, bearer credentials, private key blocks, URLs with embedded credentials, email addresses, IPv4 addresses and random strings of 32 or more characters that mix letters and digits. A blocked request gets a fixed reply and creates no Issue. Approved text becomes public, so keep confidential details out of requests. The stricter SLO alert route guard is unchanged.

### Progress notifications

After Intake approves a request, the owner also receives short private status messages: request accepted, Intake passed with the Issue link, planning started, development started and QA started. The final report with the PR link is the finished message. If a stage stops, the owner gets one message naming the stage (Intake, planning, plan review, development, QA or DEV deployment) and a fixed outcome: needs human review, needs clarification, request declined or budget exhausted. An interrupted run names the last started stage.

Messages come from fixed templates keyed by stage. They never include tokens, raw logs, agent output or other free-form text. Each message is claimed in the private `progress` table by update ID and stage attempt before it is sent, so a restart or a resumed run never repeats it. A failed notification is ignored, and a progress message waits at most 10 seconds for Telegram. It does not stop or repeat the run. `run_issue(number, intake, progress)` receives the callback and passes it to `graph.run(progress=...)`, which calls it before and after each node.

### Budget command

The owner sends exactly `/budget` in the private chat. It is the only message that does not go to Intake. The listener opens the private run trace of the latest phone-created Issue read-only and sends one reply. It makes no Issue, agent or GitHub call and creates or changes nothing.

The reply contains the repository Issue URL and the tokens and dollars for each stage: Intake, PM, Review (the consistency review), Dev, QA and Deploy. It ends with a total labeled `Budget estimate` or `Cost`. A stage with unknown usage is marked `usage partly unknown`, and the total is marked `(incomplete)`. The reply has only fixed labels, numbers and the Issue URL, never free text from the trace. Fixed replies cover a missing task or an unreadable trace. The stage figures add up to the total recorded in the run state.

### Project context

Before each Intake call the listener builds PROJECT_MAP.md in memory from the GitHub main SHA.
It refreshes origin/main if needed. Failure to verify main or retrieve Issues stops the turn
before agent spend or publication. A missing production record means release status is unknown.
Only a successful latest production deployment matching that SHA counts as deployment evidence.
It cannot establish whether an individual feature is enabled.

The map is limited to 4,200 characters from up to 60 selected files. Intake compares the
request by meaning with the map and the titles and states of up to 100 recently updated
Issues and PRs. No keyword filter selects which titles the model can see. Unsafe titles
are excluded. Retrieval commands receive no chat text. The prompt asks for at most two
targeted local lookups if uncertain. Older work and paraphrases can be missed.

For a possible duplicate Intake asks what should differ. The listener validates a cited
GitHub number against the catalog before attaching a link. An exact open or merged title match
on the first turn also forces clarification. PM receives the selected evidence privately.
The publication rules above still apply.

### Voice to task

For voice input, inject `OPENROUTER_API_KEY` into the listener from a secret store using a private environment file outside the repository. Text commands work without this key. Keep HTTP debug logging off.

Record up to 5 MiB. The listener strips speaker tags and sends the transcript through the same checks as typed requests. Speech recognition can make mistakes. Use text when exact wording matters.

The listener checks sender and chat before calling Telegram `getFile`. It downloads OGG/Opus into memory and sends it to OpenRouter for transcription. Only dictate material suitable for these providers and public GitHub Issues. The primary model is `fish-audio/transcribe-2-pro:free`. If transcription fails, the listener tries `openai/whisper-large-v3-turbo`, which may incur charges. Each model has a 30-second socket timeout and one retry after one second for transport failures, HTTP 408, 429 or server errors. If transcription fails or neither model can process the audio, follow the private reply and send a text command. Audio stays in memory. Pending conversation text is private state. Keep recordings, raw transcripts, keys and unsanitized screenshots out of logs and Git.

### Failure recovery

Keep the private SQLite database outside Git. The `conversation` table holds the active conversation and budget across restarts. The listener clears it on a final decision. The `intake_spend` table records per-update decisions and usage, including rejected and clarification turns. An interrupted Intake call needs manual reconciliation before more messages can be processed. Keep the same bot, owner, repository, mode and limits while a request is pending.

After Issue creation, resolve later review questions on the Issue with the operator. A new phone message starts a separate request.

SQLite records the update ID before any external action. Repeat deliveries are ignored even after a restart. Keep `phone.sqlite3` outside Git. A crash may require manual reconciliation. Inspect `receipts` and the Issue body marker `phone-update-<id>` before any retry. Check for a created Issue at `creating`, an existing run at `running`, or a missed reply at `report_pending`. Reuse existing Issues and runs. Never clear receipts to force replay. A transport error exits the poller. Restart it after checking connectivity. A long run blocks new tasks, so run alert delivery separately.

### Receipt reason codes

Error replies record one of these codes in the private receipt ledger.

| Code | Meaning |
| --- | --- |
| `invalid_update` | The Telegram update ID was invalid. |
| `unsafe_text` | The text failed the public-text check. |
| `voice_failed` | Voice download or transcription failed. |
| `intake_conflict` | The update conflicted with pending Intake state. |
| `intake_failed` | Intake could not proceed, for example because the bb checkout was dirty or the project lookup failed. |
| `preflight_failed` | A prerequisite failed before Issue creation. |
| `github_failed` | A GitHub request failed. |
| `issue_unverified` | The listener could not verify the created Issue. |
| `dispatch_halted` | Dispatch halted without a more specific receipt reason. |

## Read-only incidents

A trusted monitor should call `orchestrator.phone.alert(export_path, diagnose)` on each PROD SLO breach. It reads a local JSON packet, never shells out or mutates production, and sends the owner a private alert. The exporter provides only templated routes, actual trace and deploy references, and a suspected signal.

```json
{"slo":"p95","route":"/api/issues/{id}","trace":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","before":"aaaaaaa","after":"bbbbbbb","component":"api","signal":"db"}
```

Supported SLOs are `down`, `5xx` and `p95`. The component is one of `api`, `frontend`, `worker`, `db`, `ingress` or `infra`. Only the seven listed fields reach the optional classifier. Supply a trusted, time-bounded, read-only AI callable accepting that dict and returning one of `db`, `deploy`, `upstream` or `unknown`. Without a classifier, the signal drives a deterministic recommendation. Invalid classifier output or an exception produces an unknown cause. The alert includes the route, trace, changed component, compare link and recommended action. Confirm suspected causes against telemetry before acting.

## Stop messages and reason codes

When a run stops, the owner gets one fixed message. It has these lines:

1. `Stopped at <stage>: <outcome>.` The stage is Intake, planning, plan review, development, QA or DEV deployment. The outcome is needs human review, needs clarification, request declined or budget exhausted. When the stage is unknown the line is `"Stopped: …"` with the same outcome.
2. `Reason: <code>`
3. The Issue link.
4. The budget lines for that run, as in `/budget`.

Stop messages and final replies come only from fixed templates with labels, numbers, validated URLs and codes. They never contain agent output, raw logs, transcripts, secrets or free text. An Intake split request (`request_too_large`) uses the same fixed stop format with that code and never includes agent text. An Intake overrun before an Issue exists sends the fixed stop format with `Reason: budget_exhausted` and the real spend, without an Issue link. Only an Intake rejection and a plain clarification (`needs_clarification`) are different. Their reply is agent-written text passed through the public filter, and a rejection has no reason code line. A restart or resume never sends a stop message or final reply a second time.

| Code | Meaning |
| --- | --- |
| `budget_exhausted` | The allowance was below the per-turn minimum or an uncapped turn maximum, or a turn overran it. |
| `retry_limit` | A retry limit was reached, including the second failed full PM pass or an invalid task plan. |
| `malformed_reply` | A PM reply was malformed after its one repair, or the consistency review was invalid. |
| `output_overflow` | PM output was too long. |
| `review_blocked` | The consistency review found blockers that need human review. |
| `qa_failed` | QA or CI failed. |
| `deploy_pending` | QA passed and the DEV deployment is pending. The stop `Independent QA status refused` also maps to this code. |
| `request_too_large` | Intake asked the owner to split the request. |
| `needs_clarification` | The run or Intake needs an answer from the owner. |
| `declined` | Intake declined the request. |
| `interrupted` | The run stopped without a specific code and needs operator review. |
| unmapped | These stops all show as `interrupted` and need operator review: sensitive planner output, a read-only workspace change, a routing or metering change, a missing consistency review, no runnable task, an oversized task, a task changing files it does not own, and unexpected exceptions. |

`Issue changed during review` shows as `needs_clarification`. When a new graph stop reason is added, add it to `reasons.py`, its tests and this table.

## Independent QA status

For phone runs only, after graph QA passes and the PR is published, the graph posts a success commit status named `earsburning/independent-qa` with a fixed description. The GitHub API and SSH transport must both use the authorized AI workflow account. The PR must be open and non-draft, target `main`, and have its head in the same repository and on the same Issue branch as the run. The PR head and the current branch tip must both match the exact QA-reviewed commit.

The graph checks all pages of existing commit statuses. An authorized success for that head SHA already satisfies the check. The graph posts at most once per head SHA, and neither a resume nor a preview recheck posts a status. The graph never changes PR draft state.

A refusal stops the run with `Independent QA status refused` and reason code `deploy_pending`. A failed post leaves the run waiting for DEV with `deploy_pending`. Both record a private diagnostic. Follow step 7 of the [live acceptance checklist](#live-acceptance-checklist) to reconcile the PR and status before proceeding.

## DEV deployment pending

The owner gets the final reply with the preview URL only after the deployment of the PR's current head SHA is verified. The deployment must report success at the configured `EB_DEV_URL` origin. When QA passed but this is not yet true, the owner gets “DEV deployment pending”. It names step 7 of the [live acceptance checklist](#live-acceptance-checklist) and sends no preview URL. A deployment of an older SHA, a different origin or a failed status never produces a preview message. If the exact head deployment is verified and a later deployment of a different SHA exists, the final reply adds “DEV may now serve a newer revision.”

DEV deployment is an external dependency owned by the Platform, SRE & Load Lead. This adapter does not change workflows, infrastructure or cloud resources. The listener rechecks pending previews between Telegram polls and sends the one final reply when the deployment is verified.

## Live acceptance checklist

One live run is still needed. It needs the owner's real phone, a real DEV deployment and real provider spend. Offline fixtures do not replace it, and no results are claimed here.

1. **AWS and DEV prerequisites.** The Platform, SRE & Load Lead confirms that the DEV environment and its deployment workflow work for pull requests. The deployment must report success for the PR head SHA, and `EB_DEV_URL` must be the matching trusted HTTPS origin.
2. **Runner preflight.** Follow the [preflight list](#preflight). Use a private state directory, inject the listed secrets and confirm the budget. Both the GitHub API account and the SSH transport account must be the authorized AI workflow account accepted by the standing DEV gate. The product HTTPS transport is unsupported. A dirty runner checkout stops Intake in bb mode. The listener checks at startup and before each Issue, with baseline verification at startup only.
3. **Start the listener.** Run `python -m orchestrator phone`, with limit options only if you need them.
4. **Send the message.** Send exactly this text from your phone: `Покажи результаты QA в отчёте.`
5. **Watch the progress replies.** Expect, in order:
   - Request accepted.
   - Intake passed, with the Issue link.
   - Planning started.
   - Development started.
   - QA started.

   A stop message instead means the run ended. Collect the artifacts below anyway.
6. **Wait for the outcome.** On success the final reply holds the verified preview URL, the PR link, a fixed test verdict such as `QA PASS` and the budget breakdown. If the reply says “DEV may now serve a newer revision”, the verified deployment was for the exact PR head and a later deployment has a different SHA.
7. **DEV deployment pending.** If the independent QA status was refused or the post failed, inspect the private diagnostic. Ask the AI & Agent Systems Engineer to resolve the account or PR problem and check whether the authorized status already exists for the exact QA-reviewed head. If the status is absent, arrange an authorized status for that head once all the [status prerequisites](#independent-qa-status) are met. A resume or preview recheck will not post the status. Ask the Platform, SRE & Load Lead to complete or fix the DEV deployment for the PR's current head at the configured origin. The listener sends a preview for a waiting run only after verifying the deployment.
8. **Send `/budget`.** Keep the reply.
9. **Collect the artifacts:**
   - A redacted phone screenshot of the conversation.
   - The Issue.
   - The graph trace.
   - The PR.
   - The verified DEV URL.
   - The `/budget` reply.
10. **Redact.** Remove tokens, keys, cookies, chat and owner IDs, phone numbers, account or contact details, raw transcripts and recordings, and anything not meant for a public Issue. Use short commit SHAs in shared notes. Never commit raw logs or unsanitized screenshots.
11. **Stop the listener** when the run ends.
12. **Recover a stuck receipt if needed.** After the environment is fixed, inspect the receipt and `phone-update-<id>` marker in the Issue body. Confirm the existing Issue and run, then use `python -m orchestrator resume ISSUE` with that Issue number. Reuse the existing receipt and follow [Failure recovery](#failure-recovery).

## Verification

`python -B -m unittest orchestrator.test_phone -v` uses local fixtures only.

`python -B -m unittest orchestrator.test_phone_e2e -v` runs the offline end-to-end proof. A simulated text message, and a simulated voice message with a scripted transcript, pass through Intake, Issue creation, PM, consistency review, Dev, QA and verified DEV deployment. Each ends with one final reply. These are fixtures with zero real usage. They do not show live phone behavior, real deployment, real provider spend or model accuracy.

For live acceptance follow the [checklist](#live-acceptance-checklist) and preserve a redacted phone screenshot, Issue, graph trace, PR, verified DEV URL and the `/budget` reply. Measure alert time from the monitor trigger to phone receipt and check diagnostic accuracy against a controlled incident.
