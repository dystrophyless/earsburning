## Goal

The owner runs features through chats that start helper threads: feature orchestrators and role threads. While they wait, these chats schedule reminders to themselves, which spend model capacity and rarely find anything. bb already wakes a chat when a helper finishes or fails, but it does not report a helper that hangs.

After this change no chat schedules such a reminder. The existing watchdog script, which runs on a schedule without using a model, notices a hung helper, a lost report, a stuck failed helper or a finished wait, and wakes only the chat that has to act.

## Acceptance criteria

- [ ] No chat schedules reminders to itself while waiting; the process rules say so.
- [ ] The watchdog notices a helper thread of managed work that has made no progress for a set time, and wakes the chat that started it, once per hang.
- [ ] The watchdog notices a feature orchestrator whose question or result the receiving chat has not handled, and wakes the receiving chat.
- [ ] A helper that is working, or is waiting for the owner or for another change, is not reported.
- [ ] When nothing is wrong, the check uses no model and sends nothing.
- [ ] Errors and quota warnings are still recovered as before.
- [ ] Helpers of managed work are the threads started by an open marked chat, including those started by its feature orchestrators. Threads of unmarked chats, closed or stopped work, replaced chats, and archived or deliberately stopped helpers are never reported.
- [ ] A helper that is in a turn and has added nothing to its log for 30 minutes is reported as hung. A silence shorter than 30 minutes is not reported.
- [ ] A feature orchestrator that has been idle for 30 minutes with a latest status of `working`, or with no readable status, is reported when none of its own helpers is in a turn and no message is queued for it. It is not reported while one of its helpers is in a turn. It is also not reported while a retry is queued for one of its helpers or it waits for a model provider.
- [ ] A feature orchestrator's report needs handling when its latest status is `needs-owner`, `waiting:order`, `done`, `cancelled` or `cannot-continue`, or lists something to show or ask the owner. It is unhandled when the receiving chat has completed no turn since that report for 10 minutes.
- [ ] A question the receiving chat has already taken in, including one held for a later dialog, causes no further wake-up.
- [ ] A helper that failed, or ended with only a quota warning, and is still in that state 15 minutes later wakes the chat that started it once a model provider is usable.
- [ ] A chat that waits for another chat's change is woken once when that change's Issue is no longer held as open managed work. It is not woken while the Issue is still held.
- [ ] One hang, unhandled report, stuck failure or finished wait causes exactly one wake-up across repeated checks. A new one after the helper has made progress can cause another.
- [ ] No wake-up is sent to a chat that is in a turn or has an open question for the owner. A later check sends it if the problem remains.
- [ ] A wake-up that could not be sent is tried again at the next check. A failure to read one helper does not stop the check of other helpers or chats.
- [ ] A wake-up names the helper and the reason, and contains no text from thread logs or status blocks.
- [ ] The process rules say that on every wake-up a chat reads the latest status of each idle feature orchestrator, and state what it does for each wake-up reason. A hung helper is still stopped and retried once, then switched.
- [ ] The process rules replace every scheduled self-message, including those for checking a retry and for a full provider outage. Scheduled retries of a helper remain allowed.
- [ ] The watchdog guide lists what the watchdog now watches, the set times, and what it still does not cover.

## Out of scope

- Changes to how the product works.
- The watchdog stopping, retrying or replacing a helper itself. It only wakes the chat that decides.
- Changes to recovery of the marked receiving chats.
- Detecting a receiving chat that is in a turn but hung.
- Detecting a helper that keeps producing log entries without getting closer to its goal.
- Checking GitHub or pull request state from the watchdog.
- New services, automations or settings.
- Reminders already queued before this change.

## Constraints

- Make the smallest change to the existing watchdog that meets the criteria. It keeps its 5-minute script schedule and local ignored state.
- The set times are fixed: 30 minutes for a hang, 10 minutes for an unhandled report and 15 minutes for a failure.
- The watchdog never calls a model itself. Its only new action is a message to an existing chat.
- Records, output and messages added by this change hold only ids, Issue numbers, work and feature names, reasons and timestamps. Existing recovery records and output keep their current contents.
- A helper counts whether it was started through role dispatch or directly. The role gate records do not list every helper and do not define which threads are helpers.
- Role dispatch, gate records and command hooks keep working as before.
- Existing tests stay unchanged, except assertions that require scheduled self-reminders.
- An architecture decision record covers the watchdog now watching helpers.
- Depends on #27 (merged).

Track: standard
UI class: none
Owner pictures: no
