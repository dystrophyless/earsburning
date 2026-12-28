# Live rehearsal for #383

Run on 28 December 2026 before QA, with temporary threads and no file changes: a child started with `--parent-notifications stuck` and set to `muted`, which started one trivial grandchild. The temporary threads were archived afterwards.

| Item | Result |
| --- | --- |
| The grandchild's finish wakes the child | Yes, by a `[bb system]` completion message |
| The child's finished turns do not wake the parent; `tell` does | Yes. No completion message arrived; the one `tell` did |
| The grandchild's resolved notification level is `muted` | Yes (`own: inherit`, `effective: muted`, `source: parent`) |
| `watch mark` and `watch check` in the child | Exit `5` (`thread has a parent`) and exit `4` |
| `bb thread output` returns the status block | Yes |
| A check message queued with `--send-at` arrives | Yes |

Not exercised: recovery from a real quota limit and replacement of the receiving chat.
