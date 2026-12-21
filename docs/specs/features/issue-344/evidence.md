# Live capability evidence for #344

Checked on 22 December 2026 on the owner's Windows machine with temporary threads and automations, which were archived or deleted afterwards.

| Capability | Result |
| --- | --- |
| Script automation runs and reads bb state | Works with `--interpreter node` launching `python`. The script read a thread and the account pool. |
| Automation run starts a thread | Works. `bb thread spawn --prompt-file -` started a thread with no parent. |
| Automation run sends a notification | `bb push-notifications send` reported delivery to `web` and `desktop`. No mobile device is registered. |
| Running child re-parented | Works with `bb thread update <child> --parent-thread <new>`. The child's later completion reached only the new parent. |
| Deliberate stop told apart from a failure | A stop through `bb thread stop` records `system/thread/interrupted` with `reason: manual-stop`, then `turn/completed` with `status: interrupted`. |

Limits found:

- `--interpreter python3` fails with exit code 9009 because `python3` is the Windows Store alias.
- `--interpreter bash` fails because `bash` resolves to WSL, which has no distribution shell.
- In an automation `BB_CLI` is `bb.cmd`. Python `subprocess` can run it directly; `node $BB_CLI` cannot. Pass multi-line text through standard input.
- On re-parenting, the old parent gets a "no longer a child" message and runs a turn. A superseded orchestrator therefore wakes and must recognize that it was replaced.
- A stop through the bb app's own button was not tested separately.
