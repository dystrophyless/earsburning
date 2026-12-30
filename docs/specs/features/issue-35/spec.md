## Goal
The orchestrator replaces failed or retired helper threads and relies on cleanup to retire the old one first. Today cleanup stops with an error when the thread has no pending provider retry: the thread is not archived, the replacement is refused and someone has to finish the job by hand. After this change, a thread with nothing to cancel is retired normally and its replacement can start. An unknown outcome still stops the replacement.

## Acceptance criteria
- [ ] `cleanup-thread` retires a thread that has no pending provider retry: it does not require a successful cancel, and still stops, empties the queue and archives it.
- [ ] A thread with a pending retry has it cancelled and confirmed gone before anything else.
- [ ] When the retry status cannot be read, or a retry is still pending after cancel, cleanup fails and nothing else is changed.
- [ ] The planning documents of #29 describe what the code does: terminal queue rows are kept, not deleted, and a message dates a report item only when its own status block lists that item.

## Out of scope
- Other behaviour of cleanup, dispatch or the watchdog.

## Constraints
- Tests simulate the bb responses, including the failing cancel.
- The #29 planning documents are corrected to match the existing code. Their text changes only, not the behaviour it describes.
- The Issue sets the fast track: the only behaviour change is in cleanup, and the other edits are tests and document corrections, although together they may exceed the usual 1–3 files.

Track: fast
UI class: none
Owner pictures: no
