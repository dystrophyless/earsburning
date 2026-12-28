# Paid services and spending limits

Agents use paid APIs only through a separate development key whose daily limit is enforced by the provider. See [ADR 0027](../adr/0027-provider-capped-keys-for-agents.md) for the decision record and [HANDOFF.md](../HANDOFF.md) for current status.

All one-time owner actions and acceptance checks below are **still pending**. Until the owner completes them, agents cannot spend.

## What is guaranteed

- A [key limit](https://openrouter.ai/docs/guides/best-practices/capping-shared-agent-keys) of 0.50 USD with daily reset refuses new requests once that UTC day's spend reaches it.
- 0.50 USD is a **fuse, not an exact daily ceiling**. A request is [charged when it finishes](https://openrouter.ai/docs/api_reference/limits), so requests running at the same time can all pass the check, as can a [web search](https://openrouter.ai/docs/guides/features/server-tools/web-search#keys-with-a-spend-limit) in progress.
- The **development balance is the bound**. The [organization](https://openrouter.ai/docs/cookbook/administration/organization-management) has its own prepaid balance. With at most 5 USD in it, no automatic top-up and no invoicing, nothing more can be charged without a new purchase by the owner. A negative balance would be settled by the next purchase. The live site's balance stays out of reach.
- The organization has no [provider keys of its own](https://openrouter.ai/docs/guides/overview/auth/byok), whose spend would not count toward the limit by default.
- Task caps are enforced by the team's command, not by the provider. An agent that skips the command is still held by the key limit and the development balance.

Until the owner funds the organization and creates the key, agents cannot spend.

## Services

| Service | What agents get |
| --- | --- |
| OpenRouter | The development key, 0.50 USD per day |
| Monid | Nothing. No per-key limit is documented; the [API](https://docs.monid.ai/api/overview.html) shows only a shared wallet |
| Resend | Nothing. It sends mail outward |
| Polar | Sandbox token only, which moves no money |
| AWS and the production server | No usable credential on the laptop |
| X and Threads official APIs | Nothing; the product no longer uses them |
| Hacker News, Stack Exchange, Telegram | As now; free |

## Saving results

- Any script that makes paid calls writes and flushes each result before making the next call and, on a new run, skips what is already saved.
- `pilot.py score` writes rows to `scores.partial.csv`, skips rows already there and replaces `scores.csv` only when all rows are done.

## Agent rules

- Run every paid call through the team's command:

```sh
python -B -m orchestrator paid-keys run --task ID [--estimate USD --cap USD] -- <command>
```

- Never assign `OPENROUTER_API_KEY` or `EB_DEV_OPENROUTER_API_KEY` in your own shell. The command passes `OPENROUTER_API_KEY` only to the child process.
- Estimate cost from the model's published price and the number of calls. Use a small `max_tokens` and save results as they arrive. Calls within the limit need no owner approval. State the estimate, cap and spend in the task's report.
- Work that does not fit in what remains today waits for the 00:00 UTC reset. It is urgent only if a broken live site or a date the owner gave cannot wait; then ask the owner once, with the amounts.
- When a task hits its cap, stop and report. Do not open a second task for the same work.
- On `openrouter_key_limit`, stop until 00:00 UTC. On `openrouter_in_flight_budget`, wait as told and retry with the same key. On `openrouter_credits`, stop.
- Never try another key, search for or store another paid key or production secret, create keys, change limits or buy anything, including through the owner's signed-in browser. Do not enable uncapped native web search.

## Owner's one-time list

Follow these steps in order so all active key limits stay within 0.50 USD together. (If you find that a server already holds a key, leave that key in place and tell the team before going further.)

1. **Revoke old keys.** Revoke all OpenRouter keys (including management keys) and all Monid, Resend, X and Threads keys. Do not save new live keys on the laptop or in the browser; type them straight into the server during first setup ([server.md](../infra/server.md)).
2. **Fund the development organization (money decision).** Create a separate OpenRouter organization for development. Put the smallest amount the form accepts in it, at most 5 USD. Leave automatic top-up and invoicing off, and add no provider keys of your own.
3. **Test and revoke a temporary key.** Create a temporary key there with a limit of 0.01 USD or less. Save it as the user environment variable `EB_PROBE_OPENROUTER_API_KEY` and restart bb. After the team runs the refusal test below, revoke that key and remove the variable.
4. **Create the 0.50 USD development key.** Only after the temporary key is revoked, create the development key in that organization with a limit of 0.50 USD, reset daily. Save it as `EB_DEV_OPENROUTER_API_KEY` and restart bb.
5. **Clear AWS sessions.** After each setup session run `aws logout` (and `aws sso logout` if used). Reach the server through the Lightsail browser console, or with a passphrase-protected SSH key that is not loaded into an SSH agent.

To change a limit later, only the owner edits the development key on the OpenRouter keys page and tells the team the new number for `--max-usd`.

## One-time acceptance checks

**Status: pending.** The team runs these from an agent session and records the results without secret values, personal paths, addresses or account names.

- [ ] **Refusal test** (after step 3, with the temporary key). If something remains on the key, spend it with one tiny call to a paid model. Record `usage`, send one more call and require status `402` or `403` with `error.metadata.limit_source` equal to `openrouter_key_limit`. After 60 seconds `usage` is unchanged. A balance or concurrency refusal does not count.
- [ ] **No other paid credential.** List variable names only, in the environment and in local and repository env files: no Monid, Resend, X, Threads, OpenAI, Anthropic, Gemini, Google or AWS key, and no Polar token outside the sandbox. Remove lines left over from revoked keys.
- [ ] **AWS.** `aws sts get-caller-identity` fails without a profile and with every profile listed by `aws configure list-profiles`.
- [ ] **GitHub.** `gh secret list`, also for each environment, shows no paid key.
- [ ] **Providers.** The owner confirms that the development organization holds one key and that no old key remains.
- [ ] **Server.** After first setup, `ssh -o BatchMode=yes ubuntu@<host> true` is refused. This is also in the live checklist in [server.md](../infra/server.md#live-criteria-checklist).
