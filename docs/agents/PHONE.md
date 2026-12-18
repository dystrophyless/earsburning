# Mobile intake and incident adapter

This is an opt-in adapter for [#37](https://github.com/dystrophyless/earsburning/issues/37). Offline fixtures exercise the interfaces. Live phone, deployment, production alert timing and model accuracy still require separate evidence.

## Private Intake before Issue creation

On a fork, [set the target repository](DELIVERY.md#choosing-the-repository) with `EB_REPOSITORY` before starting the listener. The adapter checks the fetch and push URLs of the runner's `origin` before polling and before each Issue creation. Use the fork's own bot and credentials. An unset target expects the original repository.

Use one dedicated Telegram bot, one polling process and one private, durable state directory per bot. Do not use a bot with another poller or webhook. Inject `EB_TELEGRAM_TOKEN`, `EB_TELEGRAM_OWNER_ID` and `EB_TELEGRAM_CHAT_ID` from a secret store. The last two must be the same positive Telegram ID.

Set the required `EB_AGENT_LOGIN` in the trusted runner environment to the authorized AI workflow account. Scope its `GH_TOKEN` to this process. Before publishing an Issue, the adapter checks the authenticated GitHub login against this setting. It verifies the returned author again before starting the graph. Keep secrets out of agent and test subprocesses. Set `EB_DEV_URL` to the trusted HTTPS preview origin.

Start the [phone listener](GRAPH.md#operator-guide) only with authorization to spend the configured budget and publish approved requests. Use a clean runner checkout for bb. The listener ignores forwards, bots, other accounts and groups. **Every owner text or voice message in this private chat goes to Intake after validation, except the exact text `/budget` ([see below](#budget-command)).** Write or dictate a public AI workflow request in plain language, for example “Покажи результаты QA в отчёте.” No command or separator is required. Keep each message within 1,500 plain characters. Never include confidential details. Pattern checks cannot identify every secret.

The listener uses the graph's configured Intake role before creating an Issue. It checks the reply for sensitive content before sending or publishing it.

- On rejection, the owner receives the reason in chat. No Issue is created.
- On clarification, answer the question by text or voice. The next valid message continues the conversation, even after a restart. The initial request and up to two answers share three Intake calls. If the third call still needs clarification, the listener ends the request without an Issue.
- On approval, **the owner's request and answers plus the Intake summary become public** in one Issue labeled `phone-triggered` and `ai-agent`. The graph starts at PM, which writes the testable checklist. The run trace includes each Intake call and the approved summary. Intake and subsequent stages share the same token and dollar limits. Production still requires human approval.

The synchronous callback accepts the Issue number and the approved Intake state and events. Its result can include `stage`, `pr_url`, `dev_url`, `tokens`, `cost_usd` and `summary`. The reply accepts a repository PR URL, the configured DEV origin and a fixed test verdict such as `QA PASS` or `8 passed, 0 failed`. No raw findings are forwarded. The CLI also rechecks pending previews between Telegram polls when EB_DEV_URL is configured. A second message with the preview is sent only after the current deployment, PR and branch agree. A failed or stale recheck needs operator review. Stop the listener when the authorized experiment ends.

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

## Read-only incidents

A trusted monitor should call `orchestrator.phone.alert(export_path, diagnose)` on each PROD SLO breach. It reads a local JSON packet, never shells out or mutates production, and sends the owner a private alert. The exporter provides only templated routes, actual trace and deploy references, and a suspected signal.

```json
{"slo":"p95","route":"/api/issues/{id}","trace":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","before":"aaaaaaa","after":"bbbbbbb","component":"api","signal":"db"}
```

Supported SLOs are `down`, `5xx` and `p95`. The component is one of `api`, `frontend`, `worker`, `db`, `ingress` or `infra`. Only the seven listed fields reach the optional classifier. Supply a trusted, time-bounded, read-only AI callable accepting that dict and returning one of `db`, `deploy`, `upstream` or `unknown`. Without a classifier, the signal drives a deterministic recommendation. Invalid classifier output or an exception produces an unknown cause. The alert includes the route, trace, changed component, compare link and recommended action. Confirm suspected causes against telemetry before acting.

## Verification

`python -B -m unittest orchestrator.test_phone -v` uses local fixtures only. For live acceptance preserve a redacted phone screenshot, Issue, graph trace, PR, verified DEV URL and actual usage report. Measure alert time from the monitor trigger to phone receipt and check diagnostic accuracy against a controlled incident.
