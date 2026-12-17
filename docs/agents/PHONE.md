# Mobile intake and incident adapter

This is an opt-in adapter for [#37](https://github.com/dystrophyless/earsburning/issues/37). Offline fixtures exercise the interfaces. Live phone, deployment, production alert timing and model accuracy still require separate evidence.

## Text to task

On a fork, [set the target repository](DELIVERY.md#choosing-the-repository) with `EB_REPOSITORY` before starting the listener. The adapter checks the fetch and push URLs of the runner's `origin` before polling and before each Issue creation. Use the fork's own bot and credentials. An unset target expects the original repository.

Use one dedicated Telegram bot, one polling process and one private, durable state directory per bot. Do not use a bot with another poller or webhook. Inject `EB_TELEGRAM_TOKEN`, `EB_TELEGRAM_OWNER_ID` and `EB_TELEGRAM_CHAT_ID` from a secret store. The last two must be the same positive Telegram ID.

Set the required `EB_AGENT_LOGIN` in the trusted runner environment to the authorized AI workflow account. Scope its `GH_TOKEN` to this process. Before publishing an Issue, the adapter checks the authenticated GitHub login against this setting. It verifies the returned author again before starting the graph. Keep secrets out of agent and test subprocesses. Set `EB_DEV_URL` to the trusted HTTPS preview origin.

Only start `orchestrator.phone.poll(run_issue, state_dir)` with an authorized delivery callback. Each accepted command **publishes both fields to the public repository** and can start an engineering run. Use only public AI workflow requests. Never include private data. Input checks catch some credential patterns and cannot classify all confidential text.

```text
/task Show QA status in the run report | A failed criterion displays FAIL
```

The adapter ignores forwards, other accounts, groups and ordinary text. A task has a goal and a check separated by one pipe, each 4–240 plain characters. It creates an open Issue in the verified repository with `phone-triggered` and `ai-agent` labels. The graph handles necessity review before implementation. A phone request never grants production approval.

The synchronous callback accepts the integer Issue number. Its result can include `stage`, `pr_url`, `dev_url`, `tokens`, `cost_usd` and `summary`. The reply accepts a repository PR URL, the configured DEV origin and a fixed test verdict such as `QA PASS` or `8 passed, 0 failed`. No raw findings are forwarded. The CLI also rechecks pending previews between Telegram polls when EB_DEV_URL is configured. A second message with the preview is sent only after the current deployment, PR and branch agree. A failed or stale recheck needs operator review. Stop the listener when the authorized experiment ends.

### Voice to task

For voice input, inject `OPENROUTER_API_KEY` into the listener from a secret store using a private environment file outside the repository. Text commands work without this key. Keep HTTP debug logging off.

**Every voice message from the owner in this private chat is treated as a task.** Record up to 5 MiB. You can simply say “Хочу видеть упоминания бренда.” The listener uses the full goal after removing speaker tags and an optional “задача”, “task” or `/task` prefix. Without a separator, the Issue gets the check “Acceptance criteria are defined in the PM spec for this request.” The PM role writes the detailed criteria.

To supply a check yourself, say “Задача, добавить поиск. Проверка — поиск находит отчёт.” or “Show QA status pipe display FAIL”. The standalone words “проверка” and “pipe” ignore case and surrounding punctuation. A literal `|` also works. Both fields must pass the same public text checks as typed tasks. **Accepted requests publish immediately.** Speech recognition can make mistakes. Use text when exact wording matters.

The listener checks sender and chat before calling Telegram `getFile`. It downloads OGG/Opus into memory and sends it to OpenRouter for transcription. Only dictate material suitable for these providers and public GitHub Issues. The primary model is `fish-audio/transcribe-2-pro:free`. If transcription fails, the listener tries `openai/whisper-large-v3-turbo`, which may incur charges. Each model has a 30-second socket timeout and one retry after one second for transport failures, HTTP 408, 429 or server errors. If transcription fails or neither model can process the audio, follow the private reply and send a text command. The listener does not save audio or transcripts in the receipt ledger. Keep recordings, raw transcripts, keys and unsanitized screenshots out of logs and Git.

### Failure recovery

If the graph asks for clarification, update the existing Issue and request an operator review. Resolve rejected requests there too. Every fresh `/task` delivery creates a separate Issue. The adapter does not resume a blocked run from a chat response.

SQLite records the update ID before any external action. Repeat deliveries are ignored even after a restart. Keep `phone.sqlite3` outside Git. A crash may require manual reconciliation. Inspect `receipts` and the Issue body marker `phone-update-<id>` before any retry. Check for a created Issue at `creating`, an existing run at `running`, or a missed reply at `report_pending`. Reuse existing Issues and runs. Never clear receipts to force replay. A transport error exits the poller. Restart it after checking connectivity. A long run blocks new tasks, so run alert delivery separately.

## Read-only incidents

A trusted monitor should call `orchestrator.phone.alert(export_path, diagnose)` on each PROD SLO breach. It reads a local JSON packet, never shells out or mutates production, and sends the owner a private alert. The exporter provides only templated routes, actual trace and deploy references, and a suspected signal.

```json
{"slo":"p95","route":"/api/issues/{id}","trace":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","before":"aaaaaaa","after":"bbbbbbb","component":"api","signal":"db"}
```

Supported SLOs are `down`, `5xx` and `p95`. The component is one of `api`, `frontend`, `worker`, `db`, `ingress` or `infra`. Only the seven listed fields reach the optional classifier. Supply a trusted, time-bounded, read-only AI callable accepting that dict and returning one of `db`, `deploy`, `upstream` or `unknown`. Without a classifier, the signal drives a deterministic recommendation. Invalid classifier output or an exception produces an unknown cause. The alert includes the route, trace, changed component, compare link and recommended action. Confirm suspected causes against telemetry before acting.

## Verification

`python -B -m unittest orchestrator.test_phone -v` uses local fixtures only. For live acceptance preserve a redacted phone screenshot, Issue, graph trace, PR, verified DEV URL and actual usage report. Measure alert time from the monitor trigger to phone receipt and check diagnostic accuracy against a controlled incident.
