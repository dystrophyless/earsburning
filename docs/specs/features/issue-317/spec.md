## Goal

The owner can start and steer managed work from the phone. A Telegram message from the owner opens a bb chat session on the owner's laptop. That session acts as the orchestrator, follows the normal engineering process with role threads, and keeps the whole conversation in the same Telegram chat: clarifying questions, specification approval, design approval from screenshots, progress messages and follow-up remarks. The owner can write or use voice messages. The request stays with that session until its PR is merged or closed, the work stops before a PR exists, or the owner sends `/cancel`. Merging and production promotion stay on the computer.

## Acceptance criteria

- [ ] With the bridge running on the laptop next to bb, a text message from the allowed Telegram account opens exactly one new bb chat session that acts as the orchestrator for that request.
- [ ] The bridge replies in Telegram that the request was accepted, and names the request so the owner can recognize it.
- [ ] The phone-started session follows PROCESS.md: role threads start with the models from `.bb/roles.json`, and the session itself implements nothing.
- [ ] The session's clarifying questions arrive in the same Telegram chat, and the owner's next plain reply reaches that session as the answer.
- [ ] The specification arrives in the same Telegram chat. The session creates no Issue until the owner approves it with a plain reply.
- [ ] A reply that requests changes, rather than approving, leads to a revised specification and creates no Issue.
- [ ] The owner receives short fixed progress messages in Telegram at least for: Issue created (with link), PR opened (with link), checks passed or failed, and stopped (with a reason).
- [ ] Progress messages never include raw logs, tokens, credentials, private conversation or raw agent output.
- [ ] The phone path offers no merge, production-release or check-bypass action: the bridge has no such command, forwarded Telegram text is tagged as an owner reply that the phone session protocol treats as never authorizing these actions (the session stops with `needs_computer` instead), and production deployment requires an approving reviewer other than the requester. A message the bridge recognizes as such a request, including common English and Russian variants, gets a fixed reply that it must be done on the computer and is not forwarded.
- [ ] A message from any other Telegram account, a group, a bot or a forward opens no session and gets no reply that reveals project content.
- [ ] A message over 1,500 characters opens no session and gets a fixed reply asking for a shorter one.
- [ ] A message that fails the existing public-text or secret check opens no session and gets a fixed reply.
- [ ] Messages sent while the laptop, bb or the bridge is off are processed once, in order, when the bridge starts. Each one is acknowledged as having waited.
- [ ] After a bridge restart or crash no message is processed twice, and no pending external action (Issue creation, push, PR, Telegram send) is retried automatically.
- [ ] While a phone-started session is still active, a new request opens no second session. The owner gets a fixed reply saying a request is already in progress, and that message is not treated as an answer.
- [ ] Phone-started work enforces configurable limits on requests per day and on role threads per request. Reaching a limit stops the work with a fixed Telegram message. No role thread past the limit starts working: a bb plugin's dispatch hook rejects its first message whether it was started through the bridge or directly, and the bridge archives it. The bridge accepts no phone request while that plugin is not running.
- [ ] Invalid limit values (zero, negative, non-numeric) are rejected at bridge startup, and polling never starts.
- [ ] The bridge refuses to start, with a message naming the failed check, when the Telegram token, the allowed account or the bb connection is missing or invalid.
- [ ] PHONE.md describes only the bb phone path: setup on the laptop, starting and stopping the bridge, the message flow, the limits, fixed replies, and a live acceptance checklist.
- [ ] Automated tests cover the bridge's allowlist, length and secret rejection, deduplication after restart, the single-active-session rule, limits, invalid configuration and routing of replies, without network access.
- [ ] A voice message from the allowed account is transcribed with bb's existing transcription. The bot shows the recognized text, and nothing opens or reaches a session until the owner explicitly confirms it.
- [ ] A recognized text that the owner rejects or does not confirm is never used. A failed or empty transcription gets a fixed reply and starts nothing.
- [ ] Voice answers, approvals and follow-up remarks need the same confirmation.
- [ ] The length, public-text and secret checks run on a transcript exactly as transcription returned it, before any whitespace is changed, and again on the normalized text. A failing transcript gets a fixed reply and is not shown back.
- [ ] Photos, files and other message types get a fixed reply and are not forwarded.
- [ ] The filter rejects `secret` and `docs` separated by a tab, a newline or 1,500 spaces, and `api key docs` split by tabs or newlines.
- [ ] The filter checks text both as written and with `#` removed, and rejects `secret do#cs` and `v#1.2.3.4`.
- [ ] The filter rejects any four dot-joined numbers, including with suffixes (`?x`, `+build`, `=abc`, `%2Fadmin`) and with parts longer than three digits (`v1.2026.3.4`, `1.2.3456.4`).
- [ ] An allowed phrase hides no other content: `secret docs token=value` and `secret rotation and secret here` are rejected.
- [ ] Unsafe content is rejected when it is split by `\u2028`, `\u2029`, `\v`, `\f` or `\x85`, and trailing line breaks do not hide text over the length limit.
- [ ] Secrets still fail the check: access tokens and API keys in known provider formats (GitHub, GitLab, `sk-`, Stripe, Slack, Google, AWS, Telegram bot tokens and JWTs), bearer credentials, private key blocks, URLs with credentials (including Slack and Discord webhook URLs), email addresses, long random strings (32 or more characters mixing letters and digits), and assignments written with `:` or `=` after a key, token, secret or password word, including with a few words in between when the value looks like a credential (it has a digit, a symbol or mixed case, as in `password for db: hunter2`); free-form wording without such a separator (`password hunter2`, `password is hunter2`, dash separators) and a plain-word value after words in between are documented limits stated in PHONE.md, and the checks finish within one second on the longest text they receive, with no pathological slowdown.
- [ ] Ordinary requests pass the check, including "Fix secret rotation docs", Issue numbers, quotes, backticks, file names, HTTPS URLs without credentials, the word "token" in prose and prose where "key" is an adjective (for example `The key question is: which screen comes first?`); other false refusals are acceptable because the owner can rephrase.
- [ ] Rejected content is never forwarded, stored, logged or published, including through a replaced or shortened summary of it.
- [ ] Every agent-written text is checked for secrets in the exact form it is sent. A failing text is not sent, and the owner gets a fixed "read it on the computer" message.
- [ ] A specification too long for one Telegram message arrives complete, in ordered parts.
- [ ] An approval counts only for the latest specification or screenshot set that was fully delivered. A reply sent before that delivery, or an unclear reply, approves nothing.
- [ ] For a visual change, the bot sends every design screenshot in the same chat and asks for approval. No plan or implementation starts before the owner explicitly approves.
- [ ] A reply asking for design changes leads to revised screenshots, which need a new approval.
- [ ] The phone session and all its role threads, including recovery replacements, use bb's automatic permission review and never full access. A provider without that mode is not used for phone work.
- [ ] When an action waits for permission, the bot sends a fixed "approve this on the computer" message once. No Telegram reply can approve it, and the work continues only after a decision on the computer.
- [ ] After the PR is open, the owner's plain remarks reach the same session, and resulting fixes go to the same branch and PR.
- [ ] When a required PR check fails, the session tries to fix it on the same branch within the process and thread limits, without bypassing the check, and reports the result.
- [ ] A remark that changes the approved specification or design is implemented only after the owner approves the revision in Telegram.
- [ ] A remark asking for unrelated new work is not added to the branch. The bot says to send it after the current request ends or after `/cancel`.
- [ ] When the PR is merged, the bot sends a fixed message and accepts a new request, without any other owner action. This also happens for a merge made while the bridge was off.
- [ ] When the PR is closed without merging, the bot says so and accepts a new request. Nothing is reopened, deleted or retried.
- [ ] When the work stops before a PR exists, including when the session is stopped or archived on the computer, the bot sends the reason and accepts a new request. Any Issue and branch stay as they are.
- [ ] When the work stops while the PR is open, the bot sends the reason and the request stays active until merge, close or `/cancel`.
- [ ] `/cancel` ends the active request and stops its session and role threads so that recovery does not restart them. The Issue, branch and PR stay unchanged. With no active request it gets a fixed reply.
- [ ] If recovery replaces the phone session, Telegram messages follow the replacement and no second request is opened.
- [ ] PHONE.md states that Telegram keeps undelivered messages for at most 24 hours, so older ones are lost.
- [ ] PROCESS.md describes the phone differences: design review from screenshots only with explicit approval, permission handling, follow-up remarks, and a request that stays marked as active work until merge, close, `/cancel` or a stop before a PR.
- [ ] Automated tests also cover voice confirmation, each filter case above, design approval, the request endings, `/cancel` and permission waits, without network access.

**Note for approval: changed or contradicted text in #317.** The original checkboxes are kept word for word. Approving this specification approves these changes.

1. **"While a phone-started session is still active, a new request…"**
   - A session now stays active much longer, normally until merge.
   - While it is waiting for the owner (a question, an approval or an open PR), a plain message is treated as a reply or remark, because the bridge cannot tell it from a new request.
   - While it is working, a message gets the "already in progress" reply and must be sent again later.
2. **"…fails the existing public-text or secret check…"**: that check was removed in #309. It is rebuilt to the rules above.
3. **"Messages sent while… off are processed once…"**: this can only cover messages Telegram still holds, at most 24 hours.
4. **"The session's clarifying questions…" and "…approves it with a plain reply"**: by voice, a reply needs one extra confirmation.
5. **Out of scope, voice**: the old line allowing a "text only" reply is replaced. Voice is now in scope.
6. **"Fixed-template replies"**: exceptions are now clarifying questions, specifications, design screenshots, recognized voice text and other questions the session needs the owner to decide.
7. **"Obey PROCESS.md… exactly like chat-started ones"**: two differences.
   - Design is approved from screenshots, without the live prototype.
   - Antigravity is not used, because bb offers it no automatic permission review. It is the usual Dev model, so phone work uses the next allowed model in `.bb/roles.json`.

## Out of scope

- Removing the deterministic graph and its old phone runner (done in #309).
- Changing role models or fallback lists in `.bb/roles.json`.
- Running the bridge in AWS or exposing bb to the internet.
- A phone incident query or any incident diagnosis from Telegram.
- Merging from the phone, and automatic merging by gates. Automatic merging is a separate follow-up.
- Approving permission requests from Telegram.
- Trying a live prototype from the phone.
- The DEV preview link. It goes to a separate small follow-up Issue.
- More than one active request, or a queue of requests.
- The old per-run dollar and token budgets and the `/budget` command.
- Performing the live phone acceptance run. It is the AI & Agent Systems Engineer's follow-up with evidence.

## Constraints

- **Relation to #286:** #317 replaces #286, which was written for the removed system and is closed as superseded. Its safety intentions carry over only as stated here. Its preview link moves to the follow-up Issue.
- **Owner of the work:** AI & Agent Systems Engineer.
- **Workflow:** one Issue, one branch `issue-317/<short-description>` from current `main`, `#317` in every commit, and one PR with `Closes #317`. The owner merges.
- **Repository text:** English, the brand is written "earsburning", and documents use role names only.
- **Where it runs:** only on the owner's laptop next to bb. It relies only on what the current bb command line and plugin interface provide.
- **Secrets:** the Telegram token and allowed account stay in local configuration outside the repository. Tokens and chat identifiers never appear in logs, output, commits or Telegram messages.
- **Safety rules kept:** allowed account only, private chat only, 1,500-character limit, public-text check, no automatic replay after a break, spending limits and fixed replies except as listed in note 6.
- **Voice privacy:** audio goes only to the transcription service already configured in bb, and the bridge does not keep it afterwards. No new service is added.
- **Public content:** anything a phone request makes public (Issue, PR, commits) follows the public-text rules. Confidential details are never published.
- **Process:** production promotion and merging always need the owner on the computer. Design approval stays explicit.
- **Recovery:** a replacement session checks the current state before writing and never repeats an uncertain remote write.
- **Proposed default limits:** 3 requests per day and 25 role threads per request, both configurable. The thread count covers follow-ups and replacements.
- **Toolchain:** remaining Python follows Python 3.11+ and Ruff 0.14.14. Required CI checks are not bypassed or weakened.

Track: standard
UI class: none
