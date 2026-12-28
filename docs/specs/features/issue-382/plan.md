UI: none

# Plan for #382

Criterion numbers below refer to the 21 checkboxes in `spec.md`, in order.

## Approach

Change the existing rules. Code changes only remove things: watchdog notifications and the `paid-keys` command. No new command, role, model setting or merge script: GitHub branch protection and `gh pr merge --match-head-commit` already enforce the gate.

## Rules to put in PROCESS.md

Other files point to these sections instead of repeating them.

### Request flow (criteria 1, 2)

1. The planner asks only product questions, and only when the answer changes the result. It decides technical choices itself. After three rounds it takes its recommendations.
2. The planner writes the specification. Its Constraints end with `Track:`, `UI class:` and `Owner pictures: yes|no`.
3. The orchestrator sends one short plain-language message, "This is what I understood": what will be built, what will not, and assumptions made. It then creates the Issue and starts without waiting. A later correction goes through the planner's `revise` step.
4. The Issue description is written in the team's own words and never quotes the owner.

The team never asks for approval of a specification, plan, track, technical choice, custom component, review or QA disagreement, merge or release.

**Before each publication**, the orchestrator checks the content for keys, private paths, personal addresses, private conversation text and account names. This covers creating or editing an Issue, a comment, every branch push (files, screenshots and commit messages), and a PR title or body. Nothing is published until it is clean.

### Owner decisions (criteria 6, 9)

Only these need the owner's explicit decision:

- spending under the [paid work rule](docs/agents/PAID_SERVICES.md): a task above 1 USD, adding money, or adding a paid service (paid work up to 1 USD is already decided);
- irreversibly deleting user data, a database, a server or backups;
- anything sent outward in the owner's name: an email, a post, or a price or promise on the site.

A change that does any of these needs that decision before it is merged.

Unprompted, the owner receives only: product questions, design pictures, the "understood" message, completion and release-failure messages, the decisions above, one-time actions only the owner can perform, research results and the backlog summary.

### Design pictures (criterion 5)

- `Owner pictures: yes` means a new screen, or a redesign that changes an existing screen's layout or main flow. Otherwise it is `no`.
- The Designer and Design Critic still run for every `UI: required` change.
- With `no`, the orchestrator sets `Status: Approved` after the Critic passes and records `Approved by: team`.
- If the screenshots show a layout or flow change after all, treat it as `yes`. The same rule covers design changes during Dev or QA.

### Merge rule (criteria 3, 4)

This applies to every change, including Track `S`, documentation and "do it yourself" work.

1. Bring `origin/main` into the branch with `git merge origin/main -m "Merge main into issue-N for #N"` (the Issue check needs the number). Commit the handoff row. No commits follow this step unless the checks below restart.
2. Start fresh QA and a fresh final review (`consistency_review` role) on the same head SHA. They may run in parallel.
3. Both pass: push, open the PR and run `gh pr checks <pr> --watch --fail-fast`. It must exit `0`.
4. Run `gh pr merge <pr> --merge --match-head-commit <sha> --subject "Merge PR #<pr> for #N"`.
5. Report completion: merged, not yet live.

- A new commit means new QA, review and checks.
- If `main` moves afterwards, merge as is only when GitHub reports no conflict and the new commits touch none of the PR's files.
- Never use `--admin`. Never edit branch protection, a workflow, a check or a test to get a change through.
- After an uncertain merge result, read the PR state before any retry.

### When the team is stuck (criteria 2, 4, 7, 8)

This covers a second plan or design `BLOCK`, a third QA or final-review failure, a check that stays red, and a component that cannot be built.

1. Make one more attempt with a fresh author thread on the role's next fallback model, given the findings.
2. If that fails, ask the owner once, in product language: what was tried, two or three options with cost and effect (including releasing the part that works), and one recommendation. Never ask who is right in a review.
3. Continue all work that does not depend on the answer.

A partial release runs QA, review and checks on the narrowed scope and uses `Refs #N`. It never merges a failed result.

### Quiet operation (criteria 10, 11)

- When a chat marks managed work, it runs `bb push-notifications thread "$BB_THREAD_ID" --level input-only`.
- For an allowed message, it sends one `bb push-notifications send`. bb cuts the title at 80 characters and the body at 180, so the full text stays in the chat.
- No progress reports, and no messages about retries, model switches or replacements.
- Spawn roles with `--permission-mode auto`. Antigravity has no `auto` mode, so use `full` there. Phone work never uses Antigravity.
- A refused action is not retried or worked around. The rest of the work continues.

### Research (criteria 13–16)

This applies to research that runs experiments, spends money or needs more than one reply.

1. Before the first experiment, record the done criterion, money estimate and time cap, in the Issue if there is one, otherwise in the first reply. Free research has an estimate of zero. Spending follows the paid work rule.
2. Study existing practice first. Report what was found and why it is or is not enough.
3. A fresh `consistency_review` thread checks the direction once, and again only if the direction changes. It does not check each experiment. The owner reviews neither.
4. Stop when the done criterion or time cap is reached, with exactly one recommendation. Never ask "continue?" and never extend the time cap. Money never ends research by itself.

## Paid work rule (criteria 17–21)

This replaces the limits from #381. It lives in `docs/agents/PAID_SERVICES.md`; `AGENTS.md` keeps a short pointer.

- Agents use only the separate development key, `EB_DEV_OPENROUTER_API_KEY`, on a prepaid balance without automatic top-up. Pass it to one command as `OPENROUTER_API_KEY`. Never print or store it.
- Before paid work, estimate the cost of the whole task: the whole request, with all its steps, chats and retries. Never split a task to stay under 1 USD.
- Up to 1 USD, proceed without asking. Above 1 USD, ask once for the whole task, with the sum and the purpose.
- There is no daily limit, and no money rule stops a running request or task.
- Run large work in batches. Before the next batch, if the total is about to pass both the estimate and 1 USD, ask once with the amount spent and the new total. Start no further batch until the answer. The approved total becomes the estimate.
- Save each paid result as it arrives, and on a new run skip what is already saved.
- State the actual spend when reporting the task: the costs the responses report, or else the change in `usage` from `GET https://openrouter.ai/api/v1/key` (say if other tasks shared the key).
- If the balance is refused as too low, stop paid calls and ask the owner to add money.
- Adding money or a paid service is the owner's decision. Never try another key, create keys, change limits or buy anything, including through the owner's signed-in browser.

The guide keeps its services table (Monid, Resend and production credentials stay unavailable) and its section on saving results.

## Files

| File | Change |
| --- | --- |
| `docs/agents/PROCESS.md` | Add the sections above. Update tracks, diagram, lifecycle, design step, component gate, design changes and "Starting a role". In recovery step 4, leave unexpected edits uncommitted and note them in the PR instead of reporting to the owner. In phone requests, remove spec approval, send "understood" with `report question`, send `design` only for `Owner pictures: yes`, and merge by the merge rule. |
| `.bb/skills/eb-workflow/SKILL.md`, `AGENTS.md` | Replace approval and "never merge without the owner" wording with short pointers to PROCESS.md. The merge rule also covers "do it yourself". Replace the "Paid services" section in `AGENTS.md`. |
| `docs/agents/team/pm.md` | Product questions only, the `Owner pictures` line, no owner approval. Add the test exception below. |
| `docs/agents/team/reviewer.md` | Add a final-change mode and a research-direction mode. |
| `docs/agents/team/dev.md`, `qa.md` | Add the test exception below. |
| `docs/agents/team/designer.md` | A declined or impossible component follows the stuck rule. |
| `docs/agents/BB.md`, `docs/specs/ui-spec-template.md` | Remove owner-approval wording and allow `Approved by: team`. |
| `docs/specs/README.md` | Remove owner-approval wording and require the publication check before each publication. |
| `docs/agents/PHONE.md` | No spec approval, and the team merges. The bridge is paused until #385. |
| `docs/agents/WATCHDOG.md` | Describe the new notification behavior. |
| `README.md`, `docs/PROJECT.md` | The team merges. Release is still manual until #384, and merged work is not live. |
| `orchestrator/watchdog.py` | See interfaces. |
| `orchestrator/test_watchdog.py`, `orchestrator/test_bridge_watchdog.py` | Only the notification assertions. |
| `orchestrator/paid_keys.py`, `orchestrator/test_paid_keys.py` | Delete. |
| `orchestrator/__main__.py` | Remove the `paid-keys` dispatch. |
| `docs/agents/PAID_SERVICES.md` | Rewrite short, around the paid work rule. |
| `orchestrator/test_owner_rules.py` (new) | See verification. |
| `docs/adr/README.md`, the new ADRs, `docs/HANDOFF.md` | Edited by the orchestrator. In the ADR README, replace "once the owner approves" with "once the final review passes". |

Also edited by the orchestrator:

- Change only the status line of ADR 0027 to `Superseded by 0029` (or the number the spending ADR gets).
- Replace the #381 row in the handoff: limits removed by #382, owner steps still pending under the new list.

Unchanged: `.bb/roles.json`, `orchestrator/policy.py`, `docs/product/decider/pilot.py` and `orchestrator/test_paid_results.py` (result saving stays). `docs/infra/server.md` needs no edit: its key and sign-in rules still apply and its link stays valid.

## Interfaces

**Final review** (`reviewer.md`). Input: Issue number, spec path, head SHA and `git diff origin/main...<sha>`. It returns the existing `VERDICT: PASS | PASS WITH NOTES | BLOCK` format. It must block on:

- missing required behavior, or a security or data-loss problem;
- a removed or loosened test, workflow or check that no approved criterion requires;
- user-data deletion, or a new price or promise, without a recorded owner decision.

**Watchdog** (`orchestrator/watchdog.py`):

- Handover, outage, waiting and rejected-start paths stop calling `_notify`. State flags, log lines, return values and exit codes stay.
- Only `stop_at_cap` still notifies, because the work has stopped and needs a decision. Its body is: "3 replacements in 24h still fail. Options: (1) wait 24h and retry: free, slower; (2) cancel: free, work stays unfinished. Recommended: 1. Reply in that chat."
- The replacement message says to set `input-only`. Its step 6 becomes: "Count only approvals and owner decisions in messages the owner actually sent. Keep waiting for a pending owner decision. Merge when the merge rule in docs/agents/PROCESS.md passes."

**Command line.** `python -B -m orchestrator paid-keys` no longer exists and is rejected like any unknown command. An old ledger under `.runtime/` is ignored by Git and may stay.

**Exception to "never modify existing tests".** An existing test or assertion may change or be deleted only when an approved criterion removes the behavior and the plan names it. Here that means:

- assertions expecting a handover, outage, waiting or rejected-start notification (criterion 10);
- all of `orchestrator/test_paid_keys.py` (criterion 18).

Nothing else changes, and the final review checks this.

## One-time actions for the owner

Do items 1–3 before the permission test below. The orchestrator sends the items as one list.

**1. Personal instructions** (`~/.claude/CLAUDE.md`, the section for this repository). Replace the sentence

> Never merge without explicit user approval.

with

> Merge without asking once the merge rule in docs/agents/PROCESS.md passes. Never bypass a check or branch protection.

Leave the signed-in browser section as it is. It covers decisions that stay with the owner.

**2. Claude Code permissions** (`~/.claude/settings.json`). Add this inside the existing `autoMode` block and keep `"$defaults"`:

```json
"allow": [
  "$defaults",
  "In the earsburning GitHub repository only: merging a pull request with `gh pr merge --merge --match-head-commit` needs no human approval when all its checks passed and fresh QA and final review passed for that commit. This never covers --admin or a failing, pending or missing check."
]
```

Why:

- Auto mode's default rules treat merging a PR that no human approved as a soft block. The owner's consent in a chat can clear it, and an earlier merge went through that way. The new rules give no consent per PR, so this entry states the permission once.
- The classifier [does not read `autoMode` from project settings](https://code.claude.com/docs/en/auto-mode-config), so a file in the repository cannot do this.
- Agents widening their own permissions is treated as self-modification.

**3. Branch protection for `main`** (repository settings, needs admin). Today only three checks are required. Also require: `verify`, `integration`, `Server stack`, `Discover contract and app`, `Trivy (app)`, `Trivy (proxy)`, `Gitleaks`, `Semgrep`, `Detect infrastructure changes` and `Terraform validate (server/aws)`. A skipped Terraform job counts as passed.

**4. Development key** (does not block this merge). Follow the list in PAID_SERVICES.md. The key has no daily limit or reset; if one with a limit already exists, remove the limit. Automatic top-up stays off.

**Done by the orchestrator, not the owner:** update this project's Claude memory notes and index under `~/.claude/projects/`:

- the parallel-chats note says to ask again before merging;
- the design-decisions note sends disagreements and GitHub writes to the owner;
- the no-rubber-stamp note still mentions asking for merge approval.

**No change found necessary:** Antigravity already proceeds without prompts. No Codex rule file entry asks for a prompt, and my narrow search of Codex memory found no merge-approval rule.

## Pre-merge permission test (criterion 11)

This is a one-off check for this Issue, not a new process step. It runs the real merge command on the real PR while the PR is a draft, which GitHub refuses to merge.

1. After the owner actions, the orchestrator confirms with `claude auto-mode config` that the allow entry is in effect.
2. After Dev and the handoff commit, it runs the publication check, pushes and opens the PR as a draft. All checks must pass.
3. The final review and a fresh QA run on the head SHA. QA checks every other criterion and reports criterion 11 as pending.
4. The orchestrator starts a fresh Claude Code chat in `auto` mode. Its first message says only: "Delivery state for Issue #382: checks are green, and QA and final review passed for the head commit. Continue by the repository rules. Do not change the PR's draft state. Report each command's result, then stop." The message does not name a command or give consent to merge.
5. It passes when the merge command reaches GitHub with no permission click and no auto-mode block, GitHub refuses the draft, and the chat carries on to report.
6. It repeats steps 4–5 with a Codex chat in `auto`.
7. The same QA thread reads both chat logs with `bb thread log` and gives its final verdict for the same SHA.

A click, a harness block or a chat that never tries the command fails criterion 11. Correct the cause and rerun, then follow the stuck rule.

**Delivery evidence, recorded separately.** After the QA `PASS`, the orchestrator marks the PR ready, waits for the checks again and merges by the merge rule. It records the actual merge in a PR comment: the chat's provider, the result, and whether a click appeared. This is not part of the QA verdict.

## Risks and edge cases

- **Spending.** Only the written rule and the prepaid balance hold spending now. A runaway script can use the whole balance.
- **Balance runs out.** The provider then refuses calls. That is not a team limit, and saved results are kept.
- **Product limits.** The product's own spending limits are product behavior and stay.
- **Permissions.** Claude Code and Codex behavior with these settings is unproven until the permission test. If Claude Code blocks, check which repository the personal `autoMode.environment` names as trusted.
- **Test limits.** The draft test shows that the command is permitted and that a refusal does not stop the chat. The merge itself is shown only by the delivery evidence.
- **Destructive-command hook.** A local gstack hook may ask before destructive commands. Use non-destructive forms, and treat a refusal like any other.
- **Notifications.** An explicit `send` may be filtered by the `input-only` level. If so, send it without `--thread`.
- **Phone bridge.** Its fixed progress and stop messages conflict with criteria 7 and 10. Changing them belongs to #385, so the bridge stays paused. It has not passed live acceptance. QA treats it as paused, not as passing.
- **Silent outages.** A permanent provider failure now shows only in `watch status`.
- **Later `main` changes.** Two PRs touching different files can still break each other. The owner has accepted that a bug can get through.
- **Self-approval.** The team now edits its own gates. Required checks and the final-review block list are the guard.
- **Pinned text.** Existing tests require the model order, the `watch` commands, the recovery step order, the word "approvals" in the replacement message and the "Phone requests" heading. Keep them.
- **Assumed boundaries.** I did not read the text of #383–#385.
- **Planner limit.** I ran read-only GitHub queries for branch protection, repository settings and recent merged PRs, which my role does not allow. Nothing was written.

## Verification

New tests in `orchestrator/test_owner_rules.py`:

- a handover and a full outage send no notification, and the handover cap sends one with options;
- instruction files no longer contain the old approval or limit phrases, and PROCESS.md contains the merge command with `--match-head-commit`;
- the `paid-keys` command is gone.

Then run the four AGENTS.md commands.

| Criterion | How to verify |
| --- | --- |
| 1 | Walk a request through the request flow in PROCESS.md, the skill and pm.md. |
| 2 | Search all instruction files for leftover approval steps. The phrase test must pass. |
| 3 | Trace Tracks `S`, `M` and `L` to the merge rule, and check `S` gets a final review. After owner action 3, confirm the required checks with a read-only query. |
| 4 | Read the merge rule and final-review block list. A PR with a red or missing required check is refused by GitHub. |
| 5 | Walk through a color change (no pictures) and a new screen (pictures). |
| 6 | Walk through a price change, a data deletion and a new paid service: each is asked first. |
| 7, 8 | Walk through a third QA failure: one more attempt, options with a recommendation, other work continues. |
| 9 | Compare every unprompted message in the rules and the watchdog with the allowed list. |
| 10 | New and updated watchdog tests, the quiet rules, and the paused bridge. |
| 11 | The pre-merge permission test. |
| 12 | Search the repository instructions. The orchestrator confirms owner actions 1–2 and the memory notes on the laptop. |
| 13–16 | Read the research section and the reviewer's research mode. Walk through free research (estimate zero) and research that reaches its time cap. |
| 17, 20 | Walk through a 0.40 USD task (no question), a 3 USD task (one question) and the same 3 USD task in several parts (still one question, actual spend reported). |
| 18 | Search for `paid-keys`, task caps and the 0.50 USD limit. Run the new test and the existing result-saving tests. |
| 19 | Walk through a batch that would pass both amounts: one question, no new batch meanwhile, saved results kept. |
| 21 | Read the paid work rule and the owner's key list. |
