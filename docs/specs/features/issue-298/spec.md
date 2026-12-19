# Free check, card trial and frozen feed (#298)

Owner approved this specification on 2026-12-20. Research and earlier owner decisions are in the monetization model from Issue #291 (`docs/product/monetization-model.md`).

## Goal

earsburning lets every signed-in account use the feed, match check, decisions and AI reply drafts for free. Polling every product costs about $5.77 a month, and a purchase unlocks nothing. Solo founders and small teams who sign up need to see whether people in their category ask for products like theirs before they pay. They also need an honest answer when the category is quiet.

When the payment switch is on, an account without an active trial or plan gets **one free check** of the last 30 days for its product, across every source the paid plan watches. The check shows up to 20 posts with match percentages and allows 3 AI reply drafts. It does not start ongoing polling. The account may run the check once more after it edits the product description or search phrases.

- If the check finds at least 3 posts at 70% match or higher, the account is offered Starter ($19) or Pro ($39) with a 7-day trial. The trial requires a payment method in Polar checkout. An email reminder goes out 2 days before the first charge.
- Otherwise the account is told the category is quiet and shown what was searched. The trial is not promoted, but it can still be started from the plans page.
- An account without an active trial or plan has a frozen feed. Past posts and saved decisions stay visible but read-only. Polling, new posts and new AI drafts stop for that account.
- Accounts created before payment is switched on follow the same path, with no grace period.
- First-month refunds stay manual in the Polar dashboard.

## Acceptance criteria

**Free check**
- [ ] With the payment switch off, signed-in accounts keep the current behavior: feed, match check, decisions, AI drafts and polling. They see no free-check, trial or frozen-feed screens.
- [ ] With the switch on, a signed-in account without an active trial or plan that has never run a free check can start one for its saved product. It does not need a payment method.
- [ ] The free check searches posts from the last 30 days only, across every source the paid plan watches for that product.
- [ ] The free check result shows at most 20 posts, each with a match percentage. An account whose search yields more than 20 posts still sees exactly 20.
- [ ] During the free check the account can create up to 3 AI reply drafts. A 4th draft request is refused with a message that points to the plans. No draft is generated or billed for it.
- [ ] Running a free check does not add the account's product to scheduled polling. No collection runs for that account after the check finishes.

**Rerun**
- [ ] A second free check is refused unless the product description or search phrases changed after the first check.
- [ ] After such an edit, the account can run exactly one rerun. A third check is refused, even after further edits.
- [ ] The rerun's results replace the first check's results. It has its own limits of 20 posts and 3 drafts, and any drafts already created stay visible.
- [ ] A free check that fails because of a provider or match-check error does not count as used. The account sees an error with a retry option.

**Check outcome**
- [ ] A check with at least 3 posts at 70% match or higher shows an offer to start Starter or Pro with a 7-day trial.
- [ ] A check with fewer than 3 such posts, including a check with none, says the category is quiet. It lists the sources, phrases and 30-day window that were searched and shows no trial offer on the result screen.
- [ ] After a quiet result, the plans page still lets the account start the 7-day trial.

**Trial and plans**
- [ ] Starting Starter or Pro from the plans page or from the check offer opens Polar checkout with a 7-day trial. Checkout requires a payment method.
- [ ] An account gets at most one trial. An account that already had a trial gets checkout without a trial and is charged immediately.
- [ ] Once Polar reports an active trial or subscription, the account can use the feed, decisions and AI drafts without free-check limits, and its product enters scheduled polling.
- [ ] Exactly one reminder email goes to the account's address 2 days before the first charge. It names the plan, the amount and the charge date.
- [ ] No reminder email goes out if the trial was cancelled before the reminder time.
- [ ] The billing page shows the trial state and the date of the first charge.

**Frozen feed**
- [ ] An account without an active trial or plan that has used its free check, or that skipped it, sees its feed frozen. Past posts and saved decisions stay visible.
- [ ] A frozen account cannot create AI drafts or change decisions. Those requests are refused through the interface and the API, and every saved decision stays unchanged.
- [ ] A frozen account's product is excluded from scheduled polling for every source. Starting a trial or plan includes it again without re-entering the product.
- [ ] A cancelled trial or subscription, or one whose payment fails, leaves the account active until the end of the paid or trial period. It freezes after that.
- [ ] After the Product & Growth Lead refunds an order in the Polar dashboard and the subscription ends, the account freezes. The app has no refund screen or endpoint.

**Existing accounts and security**
- [ ] When the switch is turned on, accounts created earlier that have no active trial or plan freeze right away. On their next sign-in they are offered the free check with no grace period.
- [ ] Requests without a signed-in session cannot start a check, read its results or start checkout. They get 401.
- [ ] One account cannot read or use another account's check results, drafts or plan status.
- [ ] The access state comes only from Polar data and verified webhooks. A forged or unsigned webhook, or a value sent by the client, does not change it.

## Out of scope

- Enforcing Starter and Pro plan limits such as phrases, competitors, tracked conversations or seats. They get a separate Issue.
- Refund handling or refund eligibility checks in the app.
- A permanent free plan, a trial without a payment method, and a trial longer than 7 days.
- Price changes, annual billing, add-ons and new plans.
- Switching Polar from sandbox to production, and the production rollout itself.
- Changing match scoring or how the 70% value is computed.
- Analytics dashboards for the measures in the monetization research.

## Constraints

- **Payment switch:** payment is controlled by one switch that is off by default. Turning it off returns every account to the current behavior without losing data.
- **Polar is the source of truth:** trials, subscriptions and payment methods come from Polar. Polar errors must not expose tokens or provider responses, and they must not grant access. When Polar is unavailable, the app does not freeze an account that has a known active plan because of the outage, and it does not grant a new trial.
- **Free-check accounting:** the per-account record of checks, the rerun and the draft count survives restarts and cannot be reset by the client.
- **Cost:** the free check runs every source the paid plan watches, for 30 days only. Its cost per check is logged so it can be compared with the $0.10 estimate in unit economics.
- **Data kept when frozen:** freezing never deletes posts, decisions, drafts or product data.
- **Compatibility:** existing billing pages, routes and the signed webhook keep working. Run the OpenAPI contract and route parity checks when the API changes.
- **Wording:** user-facing copy uses the lowercase brand name "earsburning" and plain language. The reminder email is sent through the existing mailer.
- **Repository text:** repository documents name roles only, never personal accounts.
- **Refund runbook:** after a refund in the Polar dashboard, the Product & Growth Lead also ends the subscription so the account freezes.
