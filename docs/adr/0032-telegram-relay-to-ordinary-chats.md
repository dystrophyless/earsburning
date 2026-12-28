# ADR 0032. Telegram relays to ordinary chats through a program run by a bb plugin

Status: Proposed. Issue #385. Supersedes [ADR 0024](0024-telegram-bridge-to-bb.md). Changes the replacement permission rules of [ADR 0021](0021-orchestrator-watchdog.md) and [ADR 0031](0031-parallel-feature-orchestrators.md).

## Context

The owner wants Telegram and a computer chat to behave the same, including for work started on the computer. The earlier bridge handled one request at a time, with its own rules, limits, a dispatch guard and its own tracking of Issues and PRs. The owner chose no request or thread limits, a connection that starts and stops with bb, and chats that receive requests always under automatic permission review. Live checks showed that pending dialogs of other chats can be read and answered, and that a plugin service can run a child process.

## Decision

- A local program relays one Telegram account to the project's chats. It opens no inbound port.
- A bb plugin service runs it as a single direct child. The child ends when its parent stops sending a heartbeat. The bot token is a secret plugin setting.
- The program reads pending dialogs and answers them. All other owner-facing text is sent by chats with an explicit report command. Thread output is not forwarded.
- Only chats without a parent are addressed. A message is delivered only to a chat verified to be in `auto`, and delivery never changes a chat's mode.
- Every dialog answer is submitted as free text that begins with its source and says it approves no spending, deletion, outward sending or check bypass.
- A dialog that is tagged owner-only, looks like an approval or takes no free text is never answered from Telegram. A tagged approval of delivered design pictures is the one exception to the approval wording check.
- A reply to a closed question delivers nothing.
- Chats that receive requests or run a feature use `auto` and never a provider without it. The watchdog replaces them only that way. Role threads keep the existing policy.
- The dispatch guard, the limits, phone records and request tracking are removed.

## Alternatives

- **Extend the one-request bridge.** Its store, guard and monitor assume a separate kind of work.
- **Forward thread output.** It risks publishing raw agent text and cannot tell progress from an answer.
- **Do everything inside the plugin.** It would rewrite the tested Telegram and safety code and put it in the bb server process.
- **Start the program by hand or at Windows sign-in.** The owner asked for it to start and stop with bb.
- **Detect questions from text.** It would guess and send noise.

## Consequences

- Telegram works only while the laptop and the bb server run.
- A question reaches Telegram only if the chat uses a dialog or reports it.
- The approval wording check can miss or over-match. A missed approval still arrives marked, and agents must follow the rule not to treat it as approval. An over-matched question is answered on the computer.
- Anyone who controls the owner's Telegram account can start any number of requests. Changes release automatically.
- Gemini and full-access chats can no longer receive requests or run features.
- A replacement can have a wider mode than a chat that was in `accept-edits`. Such a chat can no longer take managed work.
- The plugin is full-trust code in the bb server.
