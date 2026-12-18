## Goal
The Platform, SRE & Load Lead runs earsburning in production. Today the Discover fit check from #224 can't run there. The production stack starts neither the web app nor the queue worker with the fit check flag, and the worker gets no OpenRouter key. So after #225 ships, every Discover card shows "Not checked yet" with the "fit check is off" tooltip. After this change, one Terraform on/off switch controls the fit check in production. It reuses the OpenRouter key that AI profile and reply drafts already use (#218). With the switch on, the web app and the queue worker run the fit check and cards show checked percentages. With the switch off, the production stack is exactly as it is today. Turning the check on or off is a configuration change and a normal deploy. Rollout order: first a normal deploy with the check off, which applies the fit cache migration, then the switch-on. The deploy workflow and its guard stay as they are.

## Acceptance criteria
- [ ] A Terraform switch turns the fit check on or off. It is off by default. When it is off, the app task definition, the migrate task definition and the execution role permission are identical to those produced without this change.
- [ ] With the switch on and the drafts secret ARN set, the web container (`infra/pilot/app.tf`) and the worker container (`infra/pilot/app_data.tf`) start with `--fit-check`. The worker receives `OPENROUTER_API_KEY` from the same drafts secret the web container already uses. No other container receives the key.
- [ ] Turning the switch on adds no new secret ARN to the execution role permission. The role still reads only the database secret and the optional Resend and drafts secrets it reads today.
- [ ] The key value never appears in Terraform state outputs, plans, logs, task environment variables or the repository.
- [ ] Turning the switch on with an empty drafts secret ARN fails the Terraform plan with a clear message. It never produces a container with `--fit-check` and no key.
- [ ] With the switch on, the migrate container, the database pool container and the proxy container get neither `OPENROUTER_API_KEY` nor `--fit-check`.
- [ ] With the switch on, Discover scoring keeps its current provider. The worker's new key doesn't switch request scoring to the model.
- [ ] The key reaches the containers only as a Secrets Manager reference. No task definition carries it as a plain environment value.
- [ ] The production deploy applies migration `0003_fit_matches.sql` through the existing migrate task before tasks with the fit check start. A failed migration stops the release.
- [ ] Outbound HTTPS from the app and worker tasks to `openrouter.ai` is allowed. If an egress allowlist exists, it adds only that host.
- [ ] `terraform validate` and the plan for `infra/pilot` pass in CI, with the plan showing only the expected task definition, IAM and variable changes.
- [ ] The deploy workflow and its rule that only accepts task definition and service changes are unchanged.
- [ ] If turning the switch on in production needs a permission change, because drafts aren't configured there yet, the release plan stops with the existing "Administrator apply required" error and changes nothing.
- [ ] After a deploy with the switch on, a refresh of a seeded or real request post produces a checked percentage in `GET /api/discover`. The app logs show per-attempt provider, tokens and cost and no key, post text or facts.
- [ ] AI profile and reply drafts keep working the same way with the switch on or off.
- [ ] `docs/infra/` documents how to create or rotate the secret, how to turn the check on and off, and the expected cost per post from #225 (about $0.00014 per post on the measured sample).
- [ ] `docs/infra/` describes the switch-on in this order. First, a normal deploy with the check off, which applies migration 0003. Second, only if the drafts secret isn't configured in production yet, an administrator apply of only the execution role permission for that secret, which never changes the app service. Third, setting the switch in the production deploy variables. Fourth, a normal deploy.
- [ ] `docs/infra/` describes switching off: turn the switch off in the production deploy variables and run a normal deploy. Cards then return to "Not checked yet" with the "fit check is off" tooltip, and drafts keep working.
- [ ] `docs/infra/` states that drafts and the fit check share one OpenRouter key, so their spend and any key revocation are shared.
- [ ] `docs/infra/` states that the CI plan variables need the switch on and the drafts secret ARN before a PR plan can show the switch-on changes.
- [ ] The production verification runs on an existing owner or team account that already has confirmed product facts. No new account or production data is created for it.
- [ ] The PR refers to the Issue without closing it. The Issue closes only after the owner approves and runs the production switch-on and the verification is recorded on the Issue.

## Out of scope
- Changes to the fit check code, route, model, price caps or provider order (#224).
- Any application code change. The fit check and drafts already read `OPENROUTER_API_KEY`.
- A separate OpenRouter key for the fit check. The unused fit key secret is already scheduled for deletion.
- Creating the OpenRouter account or key itself. The owner provides the secret value.
- Changes to how drafts are configured or which model they use (#218).
- Budget alerts beyond what the existing FinOps setup already covers.
- Changes to the deploy workflow, its targeted plan guard, or the deploy role's permissions.
- An egress allowlist. Outbound HTTPS on port 443 is already open to every address, and none is added.
- Running the production deploys or any administrator apply as part of the PR. The owner approves and runs them.
- Creating test accounts or seed data in production.

## Constraints
- Depends on #224 (PR #225) being merged.
- Owner: Platform, SRE & Load Lead.
- Secrets are passed through Secrets Manager references only, never as plain environment values. Never put the key value into files, commits, Issue text, PR text or logs.
- The route configuration stays in `discover/fit-route.json`. The infrastructure only supplies the flag and the key.
- The fit check uses the existing drafts secret (`earsburning/prod/openrouter-key`) through the existing drafts secret ARN variable. No step reads or prints its value.
- Production deploys and administrator applies need the owner's explicit approval.
- Follow the existing pattern for optional features in `infra/pilot`: the default is off, and a switch never widens permissions beyond the secrets already configured.
- Migration 0003 must be applied in production before any task starts with the fit check. Applied migrations stay in place on rollback.
- Repository documents use role names only.
