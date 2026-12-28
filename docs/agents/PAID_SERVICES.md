# Paid services

See [ADR 0029](../adr/0029-agents-spend-by-task-estimate.md) for the decision record and [HANDOFF.md](../HANDOFF.md) for current status.

All one-time owner actions and acceptance checks below are **still pending**. Until the owner completes them, agents cannot spend.

## Paid work rule

- Agents use only the separate development key, `EB_DEV_OPENROUTER_API_KEY`, on a prepaid balance without automatic top-up. Pass it to one command as `OPENROUTER_API_KEY`. Never print or store it.
- Before paid work, estimate the cost of the whole task: the whole request, with all its steps, chats and retries. Never split a task to stay under 1 USD.
- Up to 1 USD, proceed without asking. Above 1 USD, ask once for the whole task, with the sum and the purpose.
- There is no daily limit, and no money rule stops a running request or task.
- Run large work in batches. Before the next batch, if the total is about to pass both the estimate and 1 USD, ask once with the amount spent and the new total. Start no further batch until the answer. The approved total becomes the estimate.
- Save each paid result as it arrives, and on a new run skip what is already saved.
- State the actual spend when reporting the task: the costs the responses report, or else the change in `usage` from `GET https://openrouter.ai/api/v1/key` (say if other tasks shared the key).
- If the balance is refused as too low, stop paid calls and ask the owner to add money.
- Adding money or a paid service is the owner's decision. Never try another key, create keys, change limits or buy anything, including through the owner's signed-in browser.

## Services

| Service | What agents get |
| --- | --- |
| OpenRouter | The development key on a prepaid balance without automatic top-up |
| Monid | Nothing. No per-key limit is documented; the [API](https://docs.monid.ai/api/overview.html) shows only a shared wallet |
| Resend | Nothing. It sends mail outward |
| Polar | Sandbox token only, which moves no money |
| AWS and the production server | No usable credential on the laptop |
| X and Threads official APIs | Nothing; the product no longer uses them |
| Hacker News, Stack Exchange, Telegram | As now; free |

## Saving results

- Any script that makes paid calls writes and flushes each result before making the next call and, on a new run, skips what is already saved.
- `pilot.py score` writes rows to `scores.partial.csv`, skips rows already there and replaces `scores.csv` only when all rows are done.

## Owner's one-time list

Follow these steps in order. (If you find that a server already holds a key, leave that key in place and tell the team before going further.)

1. **Revoke old keys.** Revoke all OpenRouter keys (including management keys) and all Monid, Resend, X and Threads keys. Do not save new live keys on the laptop or in the browser; type them straight into the server during first setup ([server.md](../infra/server.md)).
2. **Fund the development organization (money decision).** Create a separate OpenRouter organization for development and fund it with an amount you choose. Leave automatic top-up and invoicing off, and add no provider keys of your own.
3. **Create the development key.** Create the development key in that organization with no limit and no reset (if a key already has a limit, remove it). Save it as `EB_DEV_OPENROUTER_API_KEY` and restart bb.
4. **Revoke any temporary test key.** If you created a temporary test key earlier, revoke it and remove its variable (`EB_PROBE_OPENROUTER_API_KEY`).
5. **Clear AWS sessions.** After each setup session run `aws logout` (and `aws sso logout` if used). Reach the server through the Lightsail browser console, or with a passphrase-protected SSH key that is not loaded into an SSH agent.

## One-time acceptance checks

**Status: pending.** The team runs these from an agent session and records the results without secret values, personal paths, addresses or account names.

- [ ] **No other paid credential.** List variable names only, in the environment and in local and repository env files: no Monid, Resend, X, Threads, OpenAI, Anthropic, Gemini, Google or AWS key, and no Polar token outside the sandbox. Remove lines left over from revoked keys.
- [ ] **AWS.** `aws sts get-caller-identity` fails without a profile and with every profile listed by `aws configure list-profiles`.
- [ ] **GitHub.** `gh secret list`, also for each environment, shows no paid key.
- [ ] **Providers.** The owner confirms that the development organization holds one key, that the key has no limit, that automatic top-up is off, and that no old key remains.
- [ ] **Server.** After first setup, `ssh -o BatchMode=yes ubuntu@<host> true` is refused. This is also in the live checklist in [server.md](../infra/server.md#live-criteria-checklist).
