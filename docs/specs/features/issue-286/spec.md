## Goal

The owner sends a short request to the earsburning Telegram bot by text or voice. It should go through the whole AI workflow without an operator: Intake, a `phone-triggered` Issue, PM, consistency review, Dev, QA and DEV deployment. The owner then gets one Telegram reply with the verified preview URL, the PR link, the test verdict and the per-stage budget.

Past phone tasks stalled before reaching a PR. #51 stopped `budget_exhausted` at PM. #68 stopped at engineering review. #88 spent $7.83 against a $3 limit and failed at PM on a malformed reply. #266 got stuck after its Issue was created because a run prerequisite was missing. Phone runs never triggered the DEV auto-deploy, because nothing posted the independent QA status. Ordinary technical wording was rejected as private, and listener failures left no diagnosable cause.

This work removes those failure modes. It stops oversized requests before any spend. It checks every run prerequisite before an Issue is published. It posts the independent QA status after the graph's own QA passes. It keeps a private, redacted diagnostic for every failure. When a run does stop, the owner gets a fixed, diagnosable message on the phone. It also closes the documentation gap from #266 with a Quick start for the phone listener.

Completion is shown offline by a scripted end-to-end proof. A live run stays open until the owner supplies real artifacts.

## Acceptance criteria

- [ ] The phone documentation has a Quick start section. In order, it lists the prerequisites, the required secrets and environment settings, the command to start the listener with its default limits, how to send a first text and voice request, what each Telegram reply means, `/budget`, and how to stop the listener.
- [ ] An offline end-to-end proof uses scripted roles and local fixtures. It runs one short request from a simulated Telegram text message through Intake, Issue creation with the `phone-triggered` and `ai-agent` labels, PM, consistency review, Dev, QA and verified DEV deployment. It ends with one final Telegram reply that contains the preview URL, the PR URL, a fixed test verdict and the `/budget` breakdown.
- [ ] The same offline proof passes when the request arrives as a simulated voice message with a scripted transcript.
- [ ] Before each agent turn, the graph refuses to start the turn when the remaining allowance is below the per-turn minimum, in either tokens or dollars. The run ends `budget_exhausted`, and the agent is never called.
- [ ] When the selected provider supports a per-call spend cap, each agent call is started with a cap no higher than the remaining allowance.
- [ ] When the selected provider supports no per-call spend cap and the remaining allowance is below one full turn's maximum, the turn is refused. The run ends `budget_exhausted` and the agent is not called.
- [ ] A turn that reports spend above the remaining allowance ends the run `budget_exhausted` with no retry of that stage. Its output is discarded. The real recorded tokens and dollars appear in the trace and in the Telegram stop message.
- [ ] A negative case reproduces #88: a scripted PM turn reports more spend than the limit. The run stops `budget_exhausted` after that single turn, with no further agent calls.
- [ ] Started with no explicit limits, the phone listener uses a default of $5 and 1,000,000 tokens per run. Explicit token and dollar options override each default independently.
- [ ] Invalid limit overrides are rejected at startup with an error, and no Telegram polling starts. Invalid means zero, negative or not a number.
- [ ] Intake asks the owner to split a request that would need more than about three task cards. No Issue is created and no PM spend occurs.
- [ ] Intake asks the owner to split or move a request that changes infrastructure (cloud resources, DNS, deployment workflows or secrets). No Issue is created.
- [ ] A short request within the size rule passes Intake unchanged. This is a negative case for the size rule.
- [ ] Phone-triggered runs use a PM compact mode that produces at most three task cards with short goals. Every acceptance criterion stays verbatim.
- [ ] When a PM reply is malformed (unparseable or missing required parts), the graph makes exactly one automatic repair request for that turn. A valid repair continues the run.
- [ ] When the single repair is also malformed, the run stops with the reason code `malformed_reply` and makes no further PM call. A repeat of #88 no longer raises an unhandled `JSONDecodeError`.
- [ ] In compact mode, PM never starts a third full rerun of its steps. After the second failed full pass, the run stops with the reason code `retry_limit`.
- [ ] A scripted run reproduces the #68 failure: a plan the consistency review should accept. The run continues past review to Dev with no escalation.
- [ ] The final Telegram reply with a preview URL is sent only after the deployment of the PR's current head SHA is verified. The verified deployment must report success at the configured DEV origin.
- [ ] When QA passes but the PR's head SHA is not yet verified on DEV, the owner gets a "DEV deployment pending" message. It names the operator checklist step, and no preview URL is sent.
- [ ] A deployment of an older SHA, a different origin or a failed status never produces a preview message. This is a negative case.
- [ ] When a run stops, the owner gets one fixed stop message. It contains the stage, the outcome, a reason code from the fixed list, the Issue link and the `/budget` breakdown for that run.
- [ ] Stop messages and final replies contain no agent output, raw logs, transcripts, secrets or free text. A scripted agent summary containing a secret-like string and arbitrary text never appears in any Telegram message.
- [ ] A restart or resume after a stop never sends the stop message or the final reply a second time.
- [ ] The phone documentation has an operator checklist for one live acceptance run. It covers the AWS and DEV prerequisites, the exact phone message to send, the expected Telegram replies at each stage, the artifacts to collect, and the redaction rules. The artifacts are a redacted phone screenshot, the Issue, the graph trace, the PR, the verified DEV URL and the `/budget` reply.
- [ ] All existing orchestrator tests, the ruff check and `python -B -m orchestrator proof` pass unchanged.
- [ ] In compact mode, a Claude CLI PM reply whose structured verdict is missing, null or not allowed for the stage (for example `Invalid verdict None for stage pm.`) is treated as malformed. It takes the single repair path. A second such reply stops the run with `malformed_reply`. Neither case starts a new full PM pass.
- [ ] Any failure that stops the listener, a run dispatch, a Telegram call or a GitHub call writes one private diagnostic record to stderr and to a private log in the listener's state directory. The record has the time, the stage or operation, the exception type and a sanitized message. Telegram failures include the HTTP status. GitHub failures include the sanitized first line of the command's error output.
- [ ] Diagnostic records never contain the bot token, GitHub or provider credentials, secret-like strings, raw Telegram or vendor response bodies, owner message text or transcripts. A scripted failure carrying each of these leaves none of them in stderr or the log.
- [ ] When a command exits on an error, it still prints a fixed message, and that message names where the private diagnostic was written. The raw exception text is never printed to stdout.
- [ ] Before Telegram polling starts, the phone listener checks every prerequisite a run needs. These are the checks from the fixed preflight list. Any failure exits with a fixed message naming the failed check, and no polling starts.
- [ ] Before each Issue creation, the listener repeats every preflight check except the baseline verification. On a failure no Issue is created. The owner gets one fixed reply naming the failed check, and the receipt records `preflight_failed`.
- [ ] A negative case reproduces #266: with the check image setting missing, or with the SSH transport account different from the authorized AI workflow account, a phone request never creates an Issue.
- [ ] Every Telegram update that ends in an error reply records a reason code from the fixed receipt list on its receipt. No receipt stays at `received` after a reply was sent.
- [ ] Ordinary technical requests pass the public-text check. These include Issue references such as `#266`, double quotes, backticks, square brackets, HTTPS URLs without credentials, @mentions, identifiers of 28 or more characters, numbers of 6 or more digits, the word "token" in prose, and the voice transcript marker `[sound effect]`.
- [ ] Secret patterns still fail the public-text check: GitHub tokens, `sk-` API keys, AWS access key IDs, Telegram bot tokens, assignments of a key, token, password or secret value, bearer credentials, private key blocks, URLs with embedded credentials, email addresses, and random strings of 32 or more characters that mix letters and digits. Each is rejected with the existing fixed reply and creates no Issue.
- [ ] After the graph's own QA passes and the PR is published, the graph posts one success commit status with the context `earsburning/independent-qa`. It is posted on the exact PR head SHA from the authenticated AI workflow account, with a fixed description and no agent text.
- [ ] The status is never posted in these cases: the PR is closed or a draft; it is not based on `main`; it comes from another repository or branch; its head SHA differs from the QA-reviewed commit; or the authenticated account differs from the authorized AI workflow account. In each case the run stops with a fixed reason and a private diagnostic, and no status exists.
- [ ] The status is posted at most once per head SHA. A resume or a preview recheck never posts it again. A failed post ends the run waiting for DEV with `deploy_pending` and a private diagnostic.
- [ ] The preview check finds the DEV deployment for the PR head SHA even when a later deployment of another SHA is the latest one. The deployment counts only with a success status at the configured DEV origin.
- [ ] When a later deployment of a different SHA exists, the preview reply adds a fixed line saying that DEV may now serve a newer revision.
- [ ] The Quick start and the live-run checklist state three things without naming personal accounts or local paths: both the GitHub API account and the SSH transport account must equal the authorized AI workflow account; a dirty checkout stops Intake in bb mode; and a stuck receipt can be resumed after the environment is fixed.
- [ ] The revision changes no existing test file. All orchestrator tests, including tests on `main` and tests added earlier on this branch, the ruff check, `python -B -m orchestrator proof` and the Node workflow test pass.

## Out of scope

- Running the live acceptance run or claiming its results. This includes the real phone message, the real AWS or DEV deployment and real provider spend.
- Changing the DEV deployment workflows, infrastructure, cloud resources or the standing DEV gate. The graph only posts the commit status that the existing gate reads.
- Changing a PR's draft state, approving or merging PRs, or posting any commit status other than `earsburning/independent-qa`.
- Production deployment or promotion. Production still requires human approval.
- Changing the bb chat process, its roles or `.bb/roles.json`.
- Editing `docs/HANDOFF.md`, FinOps figures or any file outside this track's boundary.
- Recovering or replaying the old #51, #68 or #88 ledgers.
- Automatic retry of a stuck receipt. Resuming one remains a documented operator step.
- Phone support for large or infrastructure requests. These are redirected, not run.
- Group chats, multiple owners or a second bot.

## Constraints

- **File boundary:** only `orchestrator/**` and `docs/agents/PHONE.md` may change. `infra/standing` stays unchanged.
- **Issue:** the GitHub Issue carries the labels `ai-agent`, `phone-triggered` and `bug`. Every checkbox of #266 is copied verbatim into this specification's criteria when the Issue is created.
- **PR:** the PR uses `Refs` for this Issue. It may also close #266 if all of #266's checkboxes are met. This Issue stays open until real live-run artifacts are attached.
- **No fabrication:** never invent metrics, screenshots, users, traces, logs or test results. Offline fixtures must be labeled as fixtures with zero real usage.
- **Fixed reason codes:** `budget_exhausted`, `retry_limit`, `malformed_reply`, `output_overflow`, `review_blocked`, `qa_failed`, `deploy_pending`, `request_too_large`, `needs_clarification`, `declined`, `interrupted`. Telegram messages come only from fixed templates keyed by stage, outcome and reason code.
- **Fixed receipt reason codes:** `invalid_update`, `unsafe_text`, `voice_failed`, `intake_conflict`, `intake_failed`, `preflight_failed`, `github_failed`, `issue_unverified`, `dispatch_halted`. They are stored only in the private ledger.
- **Fixed preflight list:**
  - the check image setting is present and the image exists locally;
  - docker and gitleaks are installed;
  - the role catalog is available in bb mode, or the Claude CLI is available in live mode;
  - the agent commit identity is set;
  - the GitHub API account equals the authorized AI workflow account;
  - the SSH transport account equals the authorized AI workflow account;
  - the runner checkout is clean;
  - the baseline verification passes on the current `main` revision (at startup only).

  Preflight makes no agent call and no GitHub write.
- **Default per-turn minimum:** $0.25 and 25,000 tokens, configurable. The default per-run limits are $5 and 1,000,000 tokens, overridable at startup.
- **Accounting:** all spend figures are planning estimates from the recorded rate. The `/budget` stage figures must add up to the recorded run total. Unknown usage stays marked as incomplete.
- **Diagnostics:** the private log lives in the listener's state directory outside Git, is readable only by the owner, and is capped at 1 MiB with the oldest records dropped first. Messages pass the secret redaction and are capped at 300 characters. Diagnostics are never sent to Telegram, GitHub or any provider.
- **Commit status:** it is posted only by the authenticated AI workflow account, through the same scoped credentials the graph already uses to publish. It is bound to the QA-reviewed head SHA. Its description is fixed text.
- **Public text:** the relaxed check still forbids any value the secret redaction recognizes. Approved requests remain public in the Issue, so the owner warning about confidential details stays.
- **Existing rules still apply:** the security and privacy rules in `docs/agents/PHONE.md`, including owner and chat validation, the sensitive-content check before publishing, receipts, at-most-once notifications and no secrets in subprocesses or logs.
- **Compatibility:** the existing graph stages, journal format and resume, retire and recover commands keep working for runs that are not phone runs. Older ledgers stay readable.
- **Tests:** offline only, with no network. Tests that exist on `main` are not modified. Tests added earlier in this Issue may be extended by the task that owns them. All other new tests go in new files. Supported toolchain: Python 3.11+ and Ruff 0.14.14.
- **Repository text:** use role names only, never member account names or local paths.
