## Goal
The project owner starts AI workflow tasks from the private Telegram bot. Each run records token usage and dollar cost per stage in its private run trace. Today the bot reports only one total at the end, so the owner cannot see which stage used the budget without opening the SQLite files on the runner. After this change, the owner sends `/budget` in the private chat. The bot replies with token usage and dollar cost for the latest phone-created task, broken down by stage. It also shows the total and marks unknown usage. It never publishes anything, calls an agent or touches GitHub. Success means one `/budget` message returns one reply. Its stage totals add up to what the run trace recorded, and its total equals the run state's `tokens` and `cost_usd`.
## Acceptance criteria
- [ ] When the owner sends exactly `/budget` in the private chat, the bot sends one reply. The first line is the latest phone-created Issue URL, followed by one line per recorded stage with its token count and dollar amount.
- [ ] Stage lines use the labels Intake, PM, Review, Dev, QA and Deploy, in that order, for the trace stages `intake`, `pm`, `consistency_review`, `dev`, `qa` and `deploy_dev`. Stages with no events are omitted, and repeated attempts of a stage are summed into one line.
- [ ] The reply includes `Total: <N> tokens` and a dollar line equal to the run state's `tokens` and `cost_usd`. The dollar line is labeled `Budget estimate` when the state has `estimated` true and `Cost` otherwise, and is formatted as `$` with 6 decimals.
- [ ] A stage with any event whose `tokens` or `cost_usd` is null or invalid, or whose `usage_unknown` is true, shows its known sums followed by `, usage partly unknown`, and the Total line ends with ` (incomplete)`.
- [ ] The reported task is the Issue on the `receipts` row with the highest update ID and a non-null `issue`. Older Issues in other journals are not reported.
- [ ] With no receipt that has an Issue, the reply is exactly `No task budget recorded yet.`. With a missing or unreadable journal for that Issue, the reply is exactly `Budget data unavailable.`. In both cases the listener continues polling without raising.
- [ ] `/budget` calls no Intake agent, `run_issue`, `_gh` or `_project`. It leaves the `conversation` table and the run journal file byte-identical, and sets that update's receipt status to `budget`.
- [ ] `/budget` from another user, a group, a bot or a forwarded message gets no reply and causes no journal read.
- [ ] The reply contains no event `reason`, run `summary`, Issue title, request text, thread ID, PR or DEV URL.
- [ ] A message that is not exactly `/budget`, for example `/budget please`, still goes to Intake as before.
- [ ] `docs/agents/PHONE.md` documents the `/budget` command, what it reads, the stage labels and the unknown-usage marking.
## Out of scope
Arguments to `/budget`, such as selecting an Issue or a date range. Usage for tasks not created by the phone listener. Live provider billing lookups or new pricing tables. Voice-triggered `/budget`. Changing how stages record usage. Notifications during a run (Issue 51). Unit-economics documentation (Issue 41).
## Constraints
- Use Python 3.11+ standard library only. Ruff 0.14.14 must pass: `ruff check --isolated orchestrator`.
- Treat usage data as read-only. Open the run journal `<state_dir>/issue-<N>.sqlite3` in SQLite read-only URI mode (`mode=ro`), never via `graph.Journal`, which creates tables. Check that the file exists before opening it. Never write to the journal.
- Use only figures already recorded in trace events (`stage`, `tokens`, `cost_usd`, `usage_unknown`) and the run state (`tokens`, `cost_usd`, `estimated`). Add no new pricing data.
- Keep the privacy rules: the reply contains only fixed labels, integers, formatted dollar amounts and the repository Issue URL built from `repository()`, never free text from the journal. Use the existing owner, chat, forward and bot checks in `_request`.
- Preserve existing behavior. Existing tests, CI, scripts and agent configuration are read-only and must pass unchanged: `python -B -m unittest discover -s orchestrator -t .`.
- Put new regression tests only in the new file `orchestrator/test_phone_budget.py`. Use local fixtures with `phone._telegram`, `phone._gh` and `phone._project` patched. Make no network calls and keep credentials out.
- Keep the change minimal: one command, one reply message.
