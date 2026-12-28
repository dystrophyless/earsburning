UI: none

# Plan for #381: hard spending limits for agents

## Approach

Agents get one paid key, for OpenRouter, from a separate prepaid development organization. Every other paid service is unavailable to them. The main safeguards are the provider's key limit and the small isolated balance. One command adds the per-task estimate and cap. Everything else is a written rule or a one-time acceptance check.

## What is guaranteed

- A [key limit](https://openrouter.ai/docs/guides/best-practices/capping-shared-agent-keys) of 0.50 USD with daily reset refuses new requests once that UTC day's spend reaches it.
- It is **not** an exact daily ceiling. A request is [charged when it finishes](https://openrouter.ai/docs/api_reference/limits), so requests running at the same time can all pass the check, as can a [web search](https://openrouter.ai/docs/guides/features/server-tools/web-search#keys-with-a-spend-limit) in progress.
- The [organization](https://openrouter.ai/docs/cookbook/administration/organization-management) has its own balance. With at most 5 USD in it, no automatic top-up and no invoicing, nothing more can be charged without a new purchase by the owner. A negative balance would be settled by the next purchase. The live site's balance stays out of reach.
- The organization has no [provider keys of its own](https://openrouter.ai/docs/guides/overview/auth/byok), whose spend would not count toward the limit by default.
- Task caps are enforced by the team's command, not by the provider. An agent that skips it is held by the key limit and the balance.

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

## Production holds no key

The [handoff](../../../HANDOFF.md) says the first production setup has not been done, and `earsburning.app` did not resolve on 28 December 2026. So old keys can be revoked at once without interrupting a live site, and new live keys are entered at first setup. No replacement procedure is needed. If the owner finds that a server does hold a key, they leave that key in place and tell the team before going further.

## Files

| File | Change |
| --- | --- |
| `orchestrator/paid_keys.py` (new) | `paid-keys run` |
| `orchestrator/test_paid_keys.py` (new) | Offline tests |
| `orchestrator/__main__.py` | `paid-keys` subcommand |
| `docs/product/decider/pilot.py` | Keep paid results when a run is interrupted |
| `orchestrator/test_paid_results.py` (new) | Offline test for that |
| `docs/agents/PAID_SERVICES.md` (new) | Guarantee, agent rules, owner list, acceptance checks |
| `AGENTS.md` | Short "Paid services" section |
| `docs/infra/server.md` | Live keys are entered at setup; no unattended access from the laptop |
| `docs/HANDOFF.md` | Row with pending owner actions |
| `docs/adr/0027-provider-capped-keys-for-agents.md` | Decision record |

No product code, server code or existing test changes. `docs/product/decider/larger/compare.py` already saves each result and resumes.

## Interface

```sh
python -B -m orchestrator paid-keys run --task ID [--estimate USD --cap USD] [--max-usd 0.5] -- <command> [args...]
```

Entry point: `run(argv, *, environ=None, state=None, fetch=None, spawn=None, sleep=None) -> int`.

- `fetch(key) -> (status, data)` reads `GET https://openrouter.ai/api/v1/key`, the only source of the limit, the remainder and the usage.
- `spawn(argv, env)` starts the command and returns an object with `poll()` and `stop()`; `stop()` ends the whole process tree.
- `state` defaults to `.runtime/paid/` in the main checkout, so worktrees share it.

### The ledger

One file holds `last_usage`, `last_task` and, per task, `estimate`, `cap` and `spent`. It is written atomically. A missing file is a new ledger; a damaged one stops the command with exit `2`.

**Reconciling** means: read the key's `usage`, add its growth since `last_usage` to `last_task`, and save the new `last_usage`. It happens before any new run, during a run and after it. If usage cannot be read, the ledger keeps its last known value and nothing starts, so spend from an interrupted run is counted next time instead of being discarded. If usage is lower than `last_usage`, the owner has replaced the key: the new value becomes the baseline.

### Steps

1. Take an exclusive lock, so only one paid command runs at a time.
2. Read `EB_DEV_OPENROUTER_API_KEY`. The key is accepted when it is not a management key, its limit is a number no higher than `--max-usd`, the reset is daily and it reports no own-provider spend.
3. Reconcile.
4. A new task needs `0 < estimate <= cap`. A recorded task keeps its values; different ones are refused.
5. Refuse if `spent >= cap`, or if the unspent part of the estimate exceeds what is left today. The refusal states the estimate, what is left, the 00:00 UTC reset and the daily limit that would be needed. Nothing new is recorded.
6. Save the task as `last_task`, then start the command with `OPENROUTER_API_KEY` set only for that child.
7. Every 5 seconds reconcile. At the cap, stop the process tree and exit `3`. If usage cannot be read, stop it and exit `2`.
8. After the command ends, wait 5 seconds, reconcile and print spent, cap, estimate, limit and remainder.

Exit: the command's own code; `1` refused; `2` not verifiable; `3` stopped at the cap. A key, part of a key, a raw response or an exception message is never printed.

## Saving results

- A script that makes paid calls writes and flushes each result before the next call and, on a new run, skips what is saved.
- `pilot.py score` writes rows to `scores.partial.csv`, skips rows already there and replaces `scores.csv` only when all rows are done.

## Agent rules

- Estimate from the model's published price and the number of calls. Make paid calls only through `paid-keys run`, with a small `max_tokens`, saving results as they arrive. Calls within the limit need no approval. State estimate, cap and spend in the task's report.
- Work that does not fit waits for the reset. It is urgent only if a broken live site or a date the owner gave cannot wait; then ask the owner once, with the amounts.
- At a task cap, stop and report. Do not open a second task for the same work.
- Refusal with `openrouter_key_limit`: stop until 00:00 UTC. `openrouter_in_flight_budget`: wait as told and retry with the same key. `openrouter_credits`: stop.
- Never try another key, search for or store another paid key or production secret, create keys, change limits or buy anything, including through the owner's signed-in browser. Do not enable uncapped native web search.

## Owner's one-time list

The order keeps all key limits together within 0.50 USD.

1. **Old keys.** Revoke all OpenRouter keys (including management keys) and all Monid, Resend, X and Threads keys. Live keys are created later, at first production setup, and typed straight into the server. Do not save them on the laptop or in the browser.
2. **Development balance (money decision).** Create an OpenRouter organization for development. Put the smallest amount the form accepts in it, at most 5 USD. Leave automatic top-up and invoices off and add no provider keys of your own.
3. **Refusal test.** Create a temporary key there with limit 0.01 USD or less, save it as the user environment variable `EB_PROBE_OPENROUTER_API_KEY` and restart bb. After the team's test, revoke the key and remove the variable.
4. **Development key.** Only then create the key with limit 0.50 USD, reset daily. Save it as `EB_DEV_OPENROUTER_API_KEY` and restart bb.
5. **AWS.** After each setup session run `aws logout` (and `aws sso logout` if used). Reach the server through the Lightsail browser console, or with a passphrase-protected SSH key that is not loaded into an SSH agent.

To change a limit, only you edit the development key on the OpenRouter keys page. Tell the team the new number for `--max-usd`.

## One-time acceptance checks

The team runs these from an agent session and records the results without values.

- **Refusal test** (after step 2, with the temporary key). If something remains on the key, spend it with one tiny call to a paid model. Record `usage`, send one more call and require status `402` or `403` with `error.metadata.limit_source` equal to `openrouter_key_limit`. After 60 seconds `usage` is unchanged. A balance or concurrency refusal does not count.
- **No other paid credential.** List variable names only, in the environment and in local and repository env files: no Monid, Resend, X, Threads, OpenAI, Anthropic, Gemini, Google or AWS key, and no Polar token outside the sandbox. Remove lines left over from revoked keys.
- **AWS.** `aws sts get-caller-identity` fails without a profile and with every profile listed by `aws configure list-profiles`.
- **GitHub.** `gh secret list`, also for each environment, shows no paid key.
- **Providers.** The owner confirms that the development organization holds one key and that no old key remains.
- **Server.** After first setup, `ssh -o BatchMode=yes ubuntu@<host> true` is refused. This goes into the setup checklist.

## Risks

- A day or a task can be passed by requests running together; the development balance bounds the loss.
- Spend made outside the command is counted against the last task, which stops it early rather than late.
- A signed-in browser can raise limits or add money. This stays a rule.
- The one-time checks do not notice a credential added later; the rules forbid adding one.

## Verification

| Criterion | Evidence |
| --- | --- |
| 1 | Tests for accepted and refused keys. Live: the first real run shows a 0.50 USD daily limit; the provider check above |
| 2 | Live: the refusal test. Review of the agent rules |
| 3 | Live: the credential, AWS and GitHub checks |
| 4 | The same checks and the owner's confirmation that old keys are revoked. No live site exists to interrupt |
| 5 | Test that a management key is refused. Review of the owner list |
| 6 | Tests: estimate and cap recorded before start, stop at the cap, interruption then resume keeps the spend |
| 7 | Test: work that does not fit is not started and the amounts are printed |
| 8 | Test: `pilot.py` keeps earlier rows after a refused call and does not pay for them again |

Also run `ruff check --isolated orchestrator .agents/skills/eb-redteam-qa` and `python -B -m unittest discover -s orchestrator -t .`.

Live rows wait for the owner. Until then the pull request says `Refs #381`.
