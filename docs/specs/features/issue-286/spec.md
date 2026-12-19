## Goal

The owner sends a short request to the earsburning Telegram bot by text or voice. It should go through the whole AI workflow without an operator: Intake, a `phone-triggered` Issue, PM, consistency review, Dev, QA and DEV deployment. The owner then gets one Telegram reply with the verified preview URL, the PR link, the test verdict and the per-stage budget. Past phone tasks stalled before reaching a PR. #51 stopped `budget_exhausted` at PM. #68 stopped at engineering review. #88 spent $7.83 against a $3 limit and failed at PM on a malformed reply. This work removes those failure modes. It stops oversized requests before any spend. When a run does stop, the owner gets a fixed, diagnosable message on the phone. It also closes the documentation gap from #266 with a Quick start for the phone listener. Completion is shown offline by a scripted end-to-end proof. A live run stays open until the owner supplies real artifacts.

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

## Out of scope

- Running the live acceptance run or claiming its results. This includes the real phone message, the real AWS or DEV deployment and real provider spend.
- Changing the DEV deployment workflows, infrastructure or cloud resources. DEV deployment is an external dependency.
- Production deployment or promotion. Production still requires human approval.
- Changing the bb chat process, its roles or `.bb/roles.json`.
- Editing `docs/HANDOFF.md`, FinOps figures or any file outside this track's boundary.
- Recovering or replaying the old #51, #68 or #88 ledgers.
- Phone support for large or infrastructure requests. These are redirected, not run.
- Group chats, multiple owners or a second bot.

## Constraints

- **File boundary:** only `orchestrator/**` and `docs/agents/PHONE.md` may change.
- **Issue:** the GitHub Issue carries the labels `ai-agent`, `phone-triggered` and `bug`. Every checkbox of #266 is copied verbatim into this specification's criteria when the Issue is created.
- **PR:** the PR uses `Refs` for this Issue. It may also close #266 if all of #266's checkboxes are met. This Issue stays open until real live-run artifacts are attached.
- **No fabrication:** never invent metrics, screenshots, users, traces, logs or test results. Offline fixtures must be labeled as fixtures with zero real usage.
- **Fixed reason codes:** `budget_exhausted`, `retry_limit`, `malformed_reply`, `output_overflow`, `review_blocked`, `qa_failed`, `deploy_pending`, `request_too_large`, `needs_clarification`, `declined`, `interrupted`. Telegram messages come only from fixed templates keyed by stage, outcome and reason code.
- **Default per-turn minimum:** $0.25 and 25,000 tokens, configurable. The default per-run limits are $5 and 1,000,000 tokens, overridable at startup.
- **Accounting:** all spend figures are planning estimates from the recorded rate. The `/budget` stage figures must add up to the recorded run total. Unknown usage stays marked as incomplete.
- **Existing rules still apply:** the security and privacy rules in `docs/agents/PHONE.md`, including owner and chat validation, the sensitive-content check before publishing, receipts, at-most-once notifications and no secrets in subprocesses or logs.
- **Compatibility:** the existing graph stages, journal format and resume, retire and recover commands keep working for runs that are not phone runs. Older ledgers stay readable.
- **Tests:** offline only, with no network. New tests go in new files, and existing tests are not modified. Supported toolchain: Python 3.11+ and Ruff 0.14.14.
- **Repository text:** use role names only, never member account names.
