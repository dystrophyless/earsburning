## Goal
A developer or agent working on a Windows development machine can run the required full local precheck to a result, so a Draft PR can be opened and QA and final review can start. Today every precheck step is stopped after 300 seconds, while the orchestrator test suite takes 679 seconds on Windows with Python 3.13. In that run, 430 of 432 tests passed, 2 were skipped and none failed, so the limit blocks a passing suite (and #54). After this change, the full precheck completes without skipping or weakening any check, and a hung test step is still stopped and reported as a failure.

## Acceptance criteria
- [ ] On a Windows development machine, the full precheck runs the whole orchestrator test suite to a result instead of stopping at a time limit.
- [ ] Every test that ran before still runs, with its assertions unchanged.
- [ ] A test step that hangs is still stopped and reported as a failure.
- [ ] A hung test step that has started child processes, which still hold its output open, is also stopped within a bounded time: the precheck ends with a nonzero result that names the failed step.

## Out of scope
- The Discover suite timeout in the isolated verifier, tracked in #19.
- Making the orchestrator tests run faster, or finding which tests account for the 679 seconds.
- Changing which steps the fast precheck or the full precheck runs.

## Constraints
- No check is skipped or bypassed. No new dependency.
- Every step keeps a finite time limit. The limit for the full orchestrator test suite is at least twice the measured 679 seconds. Other steps do not need a longer limit.
- A timeout must appear as an ordinary failed step, in both text and JSON results. It must not crash the precheck with an unhandled error, as the current timeout does.
- The same precheck runs again when QA and final review are launched, so the new behavior must apply there too.
- This Issue must pass its own precheck. Run it, and launch QA and final review, with the code from the Issue branch, because the code on `main` still has the 300-second limit.
- Hang behavior is verified with a short test limit, without waiting for the real limit. New tests may be added, but existing assertions stay unchanged.
- Behavior on Linux and in CI stays compatible.

Track: fast
UI class: none
Owner pictures: no
