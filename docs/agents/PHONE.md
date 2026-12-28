# Phone path

> **Paused until #385:** Do not run the bridge until #385 updates its fixed
> messages to match the current rules in [PROCESS.md](PROCESS.md). The setup
> and behavior documented below describe the paused implementation.

The owner starts and steers managed work from Telegram. A bridge on the
owner's laptop opens one bb chat session for the request. That session follows
the [phone requests rules](PROCESS.md#phone-requests) and talks to the owner in
the same Telegram chat. The team merges by the [merge rule](PROCESS.md) once
checks, QA and final review pass. Release is not available from a chat.

The path works only while the laptop, bb and the bridge are running. Automated
tests cover it offline. The [live acceptance checklist](#live-acceptance-checklist)
is still pending.

## Set up the laptop

You need:

- bb with voice transcription configured;
- `gh` logged in with access to the repository;
- Python 3.11+;
- a bb project whose source is the main checkout;
- a Telegram bot of your own, with your chat with it opened and started.

Set these variables in the terminal that runs the bridge. Keep their values out
of the repository, logs and chats.

| Variable | Value |
| --- | --- |
| `EB_TELEGRAM_BOT_TOKEN` | The bot token |
| `EB_TELEGRAM_OWNER_ID` | The numeric Telegram ID of the one allowed account |
| `EB_BRIDGE_REQUESTS_PER_DAY` | Optional, default `3` |
| `EB_BRIDGE_ROLE_THREADS` | Optional, default `25` |

The limits can also be passed as `--requests-per-day` and `--role-threads`,
which override the variables. Both must be positive whole numbers.

Update the main checkout, then install the guard plugin from it:

```sh
git pull --ff-only
bb plugin install <main checkout>/orchestrator/bridge_guard
bb plugin list
```

`eb-bridge-guard` must show as running. After a later pull that changes the
plugin, run `bb plugin reload eb-bridge-guard`.

The plugin checks every message dispatched in this bb, not only phone work. If
ordinary chats are refused because of it, run
`bb plugin disable eb-bridge-guard`. The bridge accepts no phone request while
the plugin is not running.

## Start and stop

Run from the main checkout in an ordinary terminal:

```sh
python -B -m orchestrator bridge run
```

The bridge checks, in order, `limits`, `telegram_token`, `allowed_account`,
`bb_connection` and `github`. On a failure it prints
`bridge: check failed: <name>`, exits with code `2` and never polls Telegram.
Only one bridge can run at a time (`single_instance`). It prints
`bridge: running` when ready, and warns if the guard plugin is not running.

Stop it with Ctrl+C. Stopping the bridge does not stop sessions or role
threads. Reports they send meanwhile are delivered at the next start. State is
kept in `.runtime/bridge/`, which Git ignores.

## Message flow

1. Send a text or voice message of at most 1500 characters. With no active
   request it opens one session. The bot replies
   `Request accepted: <date> #<number>` with the first 60 characters.
2. Product questions, the short "understood" summary, and any decision reserved
   to the owner arrive in the same chat. Your next plain message is the answer.
   The owner does not approve the specification; see
   [PROCESS.md](PROCESS.md#phone-requests).
3. Approve a requested design picture set (only for `Owner pictures: yes`) or
   answer an owner-level decision by replying with one of `approve`, `approved`,
   `yes`, `ok`, `да`, `одобряю` or `ок` as the whole message. Any other reply is
   a change request or a question.
4. For `Owner pictures: yes`, every design screenshot arrives in the chat. Ask
   for changes or approve. A revised screenshot set needs a new approval.
5. The bot sends fixed progress messages: Issue created, PR opened, checks
   passed or failed, stopped, merged and closed.
6. While the PR is open and the session and its role threads are idle, a plain
   message is a remark about this work. Fixes go to the same branch and PR.
7. The request ends when the PR is merged or closed, when work stops before a
   PR exists, or with `/cancel`. Then you can send a new one.

An approval counts only for the latest version that was delivered in full, and
only if you sent it after that delivery.

While a request is active, no second session opens. If the session is not
waiting for a reply and there is no idle open PR, your message gets
`A request is already in progress` and is not forwarded.

If recovery replaces the session, messages follow the replacement.

### Voice messages

A voice message can be up to 120 seconds and 20 MB. The bot sends back the
recognized text. Reply `yes` or `да` (any of the words above works) to use it.
Nothing is opened or forwarded before that. The confirmation word is not an
approval: to approve by voice, say the approval word and then confirm it.

- Any other message drops the unconfirmed voice message and is handled as
  usual.
- A confirmation sent before the recognized text arrived confirms nothing. The
  bot says it came too early, and the voice message stays pending.
- If the request or the awaited version changed meanwhile, the confirmation
  expires.
- A failed or empty transcription starts nothing.
- Audio goes only to the transcription service configured in bb and is deleted
  after transcription.

### Cancel

`/cancel` ends the active request and stops its session and role threads, so
that recovery does not restart them. The Issue, branch and PR stay unchanged.

If stopping cannot be verified yet, the bot says
`Stopping is not yet confirmed.` The bridge keeps trying. Until it succeeds,
nothing is forwarded and no new request starts. After five minutes the bot asks
you to check the computer and send `/cancel` again.

`/start` and other commands return a short help text.

## Limits

- **Requests per day:** 3 by default, counted by the laptop's local date. A
  failed start counts too.
- **Role threads per request:** 25 by default, including follow-ups and
  replacement role threads. Session chats are not counted. A thread over the
  limit does not start working, the bridge archives it and the work stops.
- **Permission mode:** the session and its role threads use bb's automatic
  permission review, never full access. Antigravity has no such mode and is not
  used.
- **Permission waits:** the bot says once to approve on the computer. No
  Telegram reply can approve it.
- **No progress:** after about 30 idle minutes with no PR and nothing awaited,
  the bot says to check the computer.

While a phone request is active, a chat you start on the computer in its Issue
worktree, or titled `#N ` (the Issue number) inside this project, counts toward
the limit and must use auto mode. Otherwise it is rejected and the bridge
archives it; over the limit, the phone work also stops. `/cancel` also stops a
computer chat that was counted, and it stays refused afterwards. A thread
started without a parent, outside that worktree and without that title is not
counted. "Send now" on an already queued message skips the guard.

## What the bridge refuses

The bridge silently ignores other accounts, groups, bots and forwards.

It does not use a message that looks like it holds a secret or private data:
tokens, keys, passwords, bearer credentials, private keys, URLs with
credentials, email addresses, long random strings, any four dot-joined numbers,
or `secret` and `api key` outside phrases such as "secret rotation docs". The
filter can be too strict; rephrase. Rejected text is not stored or forwarded.

In the paused implementation, requests to merge, release to production, force
push or skip checks, in English or Russian, are not forwarded. Under the
current rules, the team merges by the [merge rule](PROCESS.md); release is not
available from a chat.

## What the filter does not catch

The filter matches patterns, so it misses some secrets and requests. The same
secret patterns check agent text before it is sent. **Do not rely on the filter
alone:** every publication must be checked for keys, private paths, personal
addresses, private conversation text and account names before it is sent.

Only these are reliably caught:

- keys and tokens in the usual full format of GitHub, GitLab, `sk-`, Stripe,
  Slack, Google, AWS and Telegram bots, and JWTs;
- bearer credentials, private key blocks, URLs with credentials (including
  Slack and Discord webhooks) and email addresses;
- an unbroken run of 32 or more Latin letters and digits that has both;
- a password, token, key or secret word followed directly by `:` or `=` and a
  value made of letters or digits, such as `password: hunter2`,
  `password = "hunter2"` or `пароль: hunter2`.

Everything else may get through, so do not rely on the filter for it. Common
cases:

- no `:` or `=`: `password hunter2`, `password is hunter2`,
  `password - hunter2`;
- extra words or punctuation between the key word and `:`. Some such values are
  caught and others are not: `password for db: «Swordfish»` and
  `password, for db: hunter2` get through. So does a key word in curly quotes,
  `“password”: hunter2`;
- a key word the filter does not know: `passcode: swordfish`, `PIN: 1234`;
- a password in a table cell;
- a rare random string, or a random token inside a web address path;
- a release or merge request that uses no action word the filter knows. The
  backstop is the phone session's rule to stop with `needs_computer`.

It also refuses some harmless messages, which you must rephrase. Examples:

- anything that mentions deploy or release, even about their docs;
- a value with a digit after a key word, such as
  `the token lifetime in config: 30 minutes`;
- very long abbreviated code names.

## Fixed replies

| Reply starts with | Meaning |
| --- | --- |
| `This message waited while the bridge was off.` | Sent with a message that was queued before this start |
| `A request is already in progress.` | Not treated as an answer |
| `Not ready yet.` | State could not be read, or a session is starting or being replaced |
| `That request has ended.` | The message was written for the previous request |
| `This reply came before the latest version was ready.` | It approves and answers nothing |
| `The voice confirmation expired.` / `The unconfirmed voice message was dropped.` | The voice text was not used |
| `The voice message could not be transcribed.` | Nothing was started |
| `The message is too long.` / `The message looks like it holds private data` | Rejected by the checks |
| `Merging, release, force push and check bypass` | Do it on the computer |
| `Only text and voice messages are supported.` | Photos, files and other types |
| `Send a short text or voice message` | Help |
| `The daily request limit is reached.` / `The role thread limit` | A limit |
| `No suitable model provider is available.` / `The bridge guard plugin is not running.` | Fix on the computer |
| `The session start could not be confirmed.` | Check the computer before sending again |
| `Issue created:` / `PR opened:` / `Checks passed:` / `Checks failed:` | Progress with a link |
| `Work stopped:` | The reason the work stopped. With an open PR the request stays active |
| `PR merged:` / `PR closed without merging:` | The request ended |
| `No progress for a while.` | Check the computer |
| `Request cancelled.` / `There is no active request to cancel.` | Result of `/cancel` |
| `Stopping is not yet confirmed.` / `Stopping could not be confirmed.` | The request is still ending |
| `An action is waiting for permission.` / `A question is waiting.` | Act on the computer |
| `A message could not be sent here.` | Agent text failed the secret check, or a version could not be delivered in full. Read it on the computer |
| `That looks like new work.` | Send it after this request ends or after `/cancel` |
| `A message may not have been delivered.` | It will not be resent |
| `The bridge was interrupted.` | See below |

## When to send a message again

Send it again after `Not ready yet`, `That request has ended`,
`The voice confirmation expired` or
`This reply came before the latest version was ready`. These say the message was
not delivered.

After `A request is already in progress`, send it again later. After
`The unconfirmed voice message was dropped`, record the voice message again if
you still want it.

## Losses and crashes

Telegram keeps undelivered messages for at most 24 hours. Older messages sent
while the laptop, bb or the bridge was off are lost. Those still held are
handled once, in order, at the next start.

The bridge never replays or resends anything. After a crash it may say it was
interrupted. Then:

- a message of yours that was being handled may be lost; check the chat or the
  computer before sending it again;
- a message from the bridge that was being sent may be missing. If it was part
  of a specification, question or screenshot set, replies to that version are
  refused. Ask the session on the computer to send it again, or `/cancel`.

The same applies after `A message may not have been delivered`.

## Live acceptance checklist

This checklist is pending. The AI & Agent Systems Engineer runs it with
evidence.

Smoke tests of the guard plugin, using temporary threads only:

- [ ] Install the plugin and see it running in `bb plugin list`.
- [ ] Put `{"token":"smoke","limit":1,"project":"<project id>"}` in a temporary
  file, using the earsburning id from `bb status`, and run
  `bb plugin rpc call eb-bridge-guard begin --input-file <file> --json`.
- [ ] Start a temporary chat titled `smoke [eb-bridge-smoke]` in `auto` mode.
  From it, spawn two threads with `--parent-self`, both in `auto`. The second is
  over the limit and is rejected.
- [ ] Call `status` with `{"token":"smoke"}`: one thread is counted, the limit
  is hit and the second thread is listed as rejected.
- [ ] Call `end` with `{"token":"smoke","cancelled":false,"released":false}`
  and archive the temporary threads.

Live run:

- [ ] A text request opens exactly one session; the reply names it.
- [ ] An OGG voice message from Telegram is transcribed, confirmed and used.
- [ ] A product question and its answer, followed by the "understood" message
  before Issue creation (no specification approval).
- [ ] Role threads use the models in `.bb/roles.json` in `auto`; the session
  changes no product files.
- [ ] For `Owner pictures: yes`, all screenshots arrive, and no plan or code
  starts before the owner's decision on the pictures.
- [ ] A real permission wait sends one notice and continues only after a
  decision on the computer.
- [ ] A follow-up remark updates the same PR.
- [ ] `/cancel` on a temporary request stops its threads.
- [ ] Merging by the team while the bridge is off sends the merged message
  at the next start.
- [ ] Production releases stay manual on the server until #384 and are not
  available from a chat: merging to `main` deploys nothing, `release-images.yml`
  runs only on `workflow_dispatch` and pushes images without deploying, and the
  owner triggers `infra/server/release.py` directly ([server guide](../infra/server.md)).
