# UI specification for #298

Status: Approved

The owner approved these screens and texts in chat on 20 December 2026, after an independent design review.

These screens apply only while the payment switch is on. With the switch off, every screen stays as it is today, including onboarding's `Save and start my feed`.

Reuse the current app components and tokens from the root `DESIGN.md`: `PageHeader`, `EmptyState`, `Notice`, `Badge`, `Button`, `Skeleton`, `FeedPost`, the #224 match badge and the #238 `/billing/plans` pricing table.

- Add no new colors.
- Primary buttons are near-black in light theme. In dark theme they are the light key (`primary-dark` on `on-primary-dark`), never red.
- Every disabled action whose reason matters stays focusable with `aria-disabled`. Its visible reason sits next to it and is linked with `aria-describedby`.
- Every `Notice` title in this document is rendered as an `h2` with `tabIndex={-1}`, so it can take focus. An existing `Notice` title renders as a paragraph, so this needs a heading option.

Breakpoints: the sidebar layout applies from 900 px. Below 900 px the 56 px top bar and the 56 px bottom navigation apply, above the safe area. Below 600 px card actions take their own row. Check every screen at 1440 px and 360 px in light and dark themes.

Copy uses the lowercase brand "earsburning".

- `{product}` is the saved product name.
- `{sources}` lists the sources joined with commas and "and", for example "Reddit, Hacker News, X, Threads and LinkedIn".
- Dates use the medium format, for example "Dec 27, 2026". Amounts use the billing page's money format.
- `{platform}` is the post's source name.

**Trial eligibility.** An account is trial-eligible if it has never had a Polar trial. Every offer, button and note below has two forms:

| | Trial-eligible | Not eligible |
|---|---|---|
| Action | `Compare plans` or `Start free trial` | `Choose a plan` |
| Note | `Both plans start with a 7-day free trial. A card is required, and we'll email you 2 days before the first charge.` | `You've already used your free trial. You'll be charged when you subscribe.` |

The disabled-action reasons in this document mention no trial at all.

## `/feed` routing

An account with an active trial or plan, or any account while the switch is off, sees the normal feed. For every other account `/feed` opens the first matching view:

| # | Account state | View that opens | Link to the other view |
|---|---|---|---|
| 1 | No saved product | The existing `Tell us about your product before we look for posts.` empty state | none |
| 2 | A free check is running | `free-check-start` in its Running state | `View saved posts` if saved posts exist |
| 3 | A free check has finished | `free-check-result` | `View saved posts` if saved posts exist |
| 4 | No check used, and saved posts exist (from before the switch, or a trial or plan that ended) | `feed-frozen` with the matching banner, which offers `Run free check` | none |
| 5 | No check used and no saved posts | `free-check-start` | none |

- `View saved posts` opens `/feed?view=saved`, which is `feed-frozen`.
- `View free check results` opens `/feed?view=check`. It appears on `feed-frozen` whenever a finished check exists.
- `Saved drafts` opens `/feed/drafts` from `free-check-result`, from `feed-frozen` and from `free-check-rerun`, whenever at least one saved draft exists.
- Accounts that had a trial or plan before and never used a free check fall under row 4. They may run the check, and their offers use the not-eligible form.

The `view` parameter survives reloads. An invalid or unavailable value falls back to the table above.

Navigation links are ghost buttons in the page header, to the right of the h1. Below 600 px they move under the h1 as a row of text links.

## Screen `free-check-start`

**Where and who.** This view is `/feed` under routing row 5, and under row 4 after the user presses `Run free check`.

**Onboarding.** While the switch is on, the last onboarding button reads `Save and continue to free check` and opens this view. Its progress text reads `Saving…`.

**Layout.** The `Feed` h1 sits above one card as wide as the feed column. The page has no folder menu, filters or preferences.

- Heading, an `h2` (t-h3): `See who asked for something like {product}`
- Body: `We'll look through the last 30 days on {sources} and show up to 20 posts with a match score. You can draft 3 replies with AI. This check is free and needs no card.`
- t-meta line: `The check runs once. It doesn't keep looking for new posts.`
- Actions:
  - Primary `Run free check`
  - Ghost `Edit product first`, which opens `/product`
  - Ghost `Skip and see plans`, which opens `/billing/plans`

**States.**

| State | What shows |
|---|---|
| Ready | The card above. |
| Starting | The primary button reads `Starting…` and is disabled. |
| Running | The existing feed loading pattern. A `role="status"` line reads `Checking the last 30 days on {sources}…`, with three `aria-hidden` skeleton posts. Below them in t-meta: `This can take a few minutes. You can leave this page. Your results will be here when you come back.` |
| Failed | This includes the case where the match check could not score enough posts (see `free-check-result`, Scoring). An `EmptyState` with the alert icon and `role="alert"`. Title: `The check couldn't finish.` Body: `Something went wrong on our side or at a source. This didn't use up your free check.` Primary action: `Try again`, which takes focus. |
| Refused | Another tab already started or used the check. The page reloads into the view chosen by routing. |

**Keyboard and screen reader.** When a running check finishes while the page is open, focus moves to the result's outcome heading, and a status announces `Check finished.`

**Mobile.** At 360 px the card is full width with `lg` padding. The three buttons stack at full width with the primary first.

## Screen `free-check-result`

**Where and who.** This view is `/feed` under routing row 3, or `/feed?view=check`.

**Layout.** In order:

1. The `Feed` h1 with navigation links: `View saved posts` and `Saved drafts`, each only when it applies.
2. The outcome `Notice`, Offer or Quiet below.
3. A summary row in t-meta: `Free check · last 30 days · {sources} · checked {date}`. Next to it are the draft counter `AI drafts: {used} of 3 used`, which is a polite live region, and the `free-check-rerun` control.
4. Up to 20 `FeedPost` cards, highest match first.

The list has no Inbox or Done folders, age tabs, sort menu or Feed preferences. Saved Inbox preferences, such as a minimum match or deselected sources, are ignored here, so every result stays visible.

**Scoring.**

- Every card shows a numbered #224 badge (`{n}% match`) with its band tooltip.
- During the check each post's scoring is retried. A post that still has no percentage, or that gets the #224 "No requirements" result, is left out of the 20 and out of `{n}`.
- When posts were left out, the summary row adds: `{k} posts couldn't be scored and aren't shown.`
- If the match check is unavailable for the whole check, or scores fewer than half of the posts found, the check counts as failed and is not used up. The view shows the Failed state of `free-check-start`.

### Card behavior in this view (restricted)

- `Reply` opens the editor, where the user can write freely.
- `Draft with AI` and `Redraft with AI` each use one AI draft when they finish successfully. A failed request shows the existing message `The AI couldn't draft a reply. Write it yourself.` and does not count.
- `Copy & open post` works. Its confirmation popup and its screen-reader announcement both read `Copied. Paste your reply on {platform}.` with no mention of replying or Done, and the popup has no `Mark as replied` button.
- `Skip`, `Mark as replied` and `Restore` are removed from the card. In their place, one t-meta line under the actions reads: `Sorting posts requires a plan.` followed by an inline link `See plans` to `/billing/plans`. The line is linked to the editor's action group with `aria-describedby`.

### Variant Offer (at least 3 posts at 70% match or higher)

A `Notice` with tone `success`:

- Heading: `We found {n} posts with a match of 70% or higher.`
- Body: `Keep watching for new posts with Starter at $19 / month or Pro at $39 / month.` followed by the trial-eligibility note.
- Action:
  - Trial-eligible: primary `Compare plans`, which opens `/billing/plans`
  - Not eligible: primary `Choose a plan`, which opens `/billing/plans`

### Variant Quiet (fewer than 3 posts at 70% match or higher)

A `Notice` with tone `neutral`:

- Heading: `This category is quiet right now.`
- Body: `In the last 30 days we found {n} posts with a match of 70% or higher.` followed by a description list:
  - `Sources`: {sources}
  - `Phrases`: the saved phrases, separated by commas
  - `Dates`: {start} to {end}
- Only while a rerun remains available: `Edit your search phrases and run one more free check.`, with a secondary `Edit search phrases` that opens `/product`.
- No trial offer or plan action in the notice.

If no post can be shown, the list is replaced by an `EmptyState` with the search icon. Its title reads `No posts matched in the last 30 days.` and it has no body.

**Draft states.**

| State | What shows |
|---|---|
| 0–2 used | `Draft with AI` and `Redraft with AI` are enabled. |
| 3 used | Both are `aria-disabled` on every card. The visible reason reads `You've used your 3 free AI drafts.` with an inline link `See plans`. The counter reads `AI drafts: 3 of 3 used`. |
| Refused by the server | This covers a 4th request or a second tab. A toast reads `You've used your 3 free AI drafts.` The editor text stays, and the counter updates. |

**Other states.** Loading uses the existing feed skeleton. A load error uses the existing `Couldn't load the feed.` with `Try again`.

**Keyboard and screen reader.** After a check finishes, focus goes to the outcome `h2`. The outcome notice has no alert role and is read in order. The counter announces each change, for example `AI drafts: 2 of 3 used.`

**Mobile.**

- Notice actions are full width.
- The summary row wraps: first the source line, then the counter and the rerun control on their own row.
- The reply sheet keeps the existing modal behavior from `DESIGN.md`. Check at 360 px that its pinned actions and the copy confirmation are not hidden behind the bottom navigation or the safe area.

## Screen `free-check-rerun`

**Where and who.** This control sits in the `free-check-result` summary row.

| State | Control | Text |
|---|---|---|
| Not available yet | Secondary `Check again`, with `aria-disabled` | Reason, linked with `aria-describedby`: `Edit your product description or phrases to run one more free check.` Link: `Edit product` to `/product` |
| Available | The product description or phrases changed since the last check. Secondary `Check again` | t-meta: `1 free check left.` |
| Confirm | Dialog (bottom sheet below 600 px). Title: `Run your last free check?` | Body: `We'll search the last 30 days again with your current phrases. This replaces your results and gives you 3 new AI drafts. Your previous drafts will still be available in Saved drafts.` Buttons: primary `Run check` and `Cancel` |
| Running | The result list shows the Running state from `free-check-start`. The outcome notice is hidden. | `Checking the last 30 days on {sources}…` |
| Finished | The new results and outcome replace the old ones. The counter resets to `AI drafts: 0 of 3 used`. | Status: `Check finished. You have 3 new AI drafts.` |
| Failed | The previous results and counter stay. An error `Notice` appears above them. | `The check couldn't finish. This didn't use up your free check.` Action: `Try again` |
| Used | The control is removed. | t-meta: `You've used your free checks.` |
| Refused by the server | The control switches to the state the server reports, and a toast explains why. | The matching text above |

**Product page.** After a save that makes a rerun possible, a polite status under the Save bar reads: `Saved. You can run one more free check from the feed.`

**Keyboard and screen reader.**

- In the dialog, focus starts on `Run check`. Escape cancels, focus stays inside the dialog, and focus returns to `Check again` when it closes.
- At 360 px the bottom sheet sits above the bottom navigation and the safe area. The bottom navigation is inert while the sheet is open, and the sheet's buttons are fully visible and reachable.

## Screen `saved-drafts`

**Where and who.** `/feed/drafts`, for an account without an active trial or plan that has at least one reply written or drafted during a free check. Saved drafts are kept on the account, so they survive reruns, reloads and other devices.

**Layout.**

- h1: `Saved drafts`. Next to it is a ghost `Back to feed`, which opens the view chosen by routing.
- t-meta intro: `Replies you wrote or drafted with AI during your free checks. They stay here even when the post is no longer in your results.`
- A list of cards, newest first. Each card has:
  - The post title as a link that opens the post in a new tab, with visually hidden `(opens in a new tab)`.
  - t-meta: `{platform} · {post date} · from your check on {date}`.
  - The match badge if the post had one.
  - The reply text in a read-only field.
  - One action, secondary `Copy`. Its confirmation reads `Copied. Paste your reply on {platform}.`

The list has no editing, AI drafting, Skip or Replied.

**States.**

| State | What shows |
|---|---|
| Loading | Three skeleton cards. |
| Error | `EmptyState`. Title: `We couldn't load your saved drafts.` Action: `Try again`. |
| Empty | This only happens when the page is opened directly. `EmptyState` with the feed icon. Title: `No saved drafts yet.` Body: `Replies you write during a free check appear here.` |
| Copy failed | The existing copy-failure message from `FeedPost`. |

**Keyboard and screen reader.**

- Each card is an `article` labeled by its title.
- The read-only field has the label `Your reply to {author}`, is focusable and announces itself as read-only.
- The copy confirmation is a polite status.

**Mobile.** Cards are full width. `Copy` is full width below the text. The page ends above the bottom navigation and the safe area.

## Screen `feed-frozen`

**Where and who.** This view is `/feed` under routing row 4, or `/feed?view=saved` for any account without an active trial or plan that has saved posts.

**Layout.**

- The normal feed: folder menu, age tabs, sort and Feed preferences, with saved posts and decisions.
- Navigation links: `View free check results` and `Saved drafts`, each only when it applies.
- A `Notice` with tone `neutral` and the clock icon above the controls. Its heading is an `h2`.
- Below the controls in t-meta: `Not checking for new posts.` This replaces "We check again every 15 minutes".

**Banner by account state.**

| Account | Heading | Body | Actions |
|---|---|---|---|
| Never subscribed, check unused | `earsburning now needs a plan to keep looking for posts.` | `Your saved posts and decisions are kept. New posts have stopped. Run a free check of the last 30 days to see what you'd get.` | Primary `Run free check`, ghost `See plans` |
| Trial or plan ended, check unused | `Your feed is paused.` | `Your {plan} {trial or plan} ended on {date}. Your saved posts and decisions are kept, but we've stopped looking for new posts. You can still run one free check of the last 30 days.` | Primary `Choose a plan`, ghost `Run free check` |
| Check used, or trial or plan ended with the check used | `Your feed is paused.` | `Your saved posts and decisions are kept, but we've stopped looking for new posts.` followed by the trial-eligibility note | Trial-eligible: primary `Start free trial`. Not eligible: primary `Choose a plan`. Both open `/billing/plans`. |

**Read-only cards.**

- `Reply` and `Continue reply` open the editor read-only, showing any text already written, with the label `Your reply (read only)`.
- `Draft with AI`, `Redraft with AI`, `Skip`, `Mark as replied`, `Restore` and Undo are removed. A t-meta line under the editor actions, linked with `aria-describedby`, reads: `Your feed is paused. Choose a plan to make changes.`
- `Cancel` and `Copy & open post` remain. The copy confirmation and its announcement read `Copied. Paste your reply on {platform}.`, with no `Mark as replied`.
- Feed preferences still work, because they only change the view on this device.
- Nothing polls.

**States.**

| State | What shows |
|---|---|
| Loading | The existing feed skeleton. |
| Load error | The existing feed error with `Try again`. |
| No saved posts | Only possible through `?view=saved`. `EmptyState` with the clock icon. Title: `You have no saved posts.` Action: `Back to feed`. |
| Refused by the server | A decision or draft from a stale tab. Any optimistic change rolls back. Toast: `Your feed is paused. Choose a plan to make changes.` |

**Keyboard and screen reader.** The banner comes before the feed controls in tab order and is not a live alert. The read-only editor is focusable and announces itself as read-only.

**Mobile.** The banner is full width with its actions stacked. The read-only sheet keeps the existing modal behavior. Check at 360 px that `Cancel` and `Copy & open post` stay above the bottom navigation and the safe area.

## Screen `billing-trial`

**Where and who.** Changes to `/billing/plans` and `/billing` for signed-in accounts while the switch is on.

### `/billing/plans`

**Trial-eligible accounts.**

- A t-meta line `7-day free trial` sits under each price.
- The footer buttons read `Start free trial`. The visible suffix ` of {plan}` is hidden below 600 px. The `aria-label` reads `Start a 7-day free trial of {plan}, then ${price} per month`.
- The note under the table reads: `A card is required to start the trial. You won't be charged until {date in 7 days}. Cancel before then and you pay nothing. We'll email you 2 days before the first charge.`

**Accounts that are not eligible.**

- No trial line under the prices.
- The buttons keep today's `Choose {plan}` label and `aria-label`.
- The note reads: `You've already used your free trial. You'll be charged when you subscribe.`

**Checkout pending** (see `/billing` below):

- Both buttons are `aria-disabled`.
- The reason under the table reads `We're confirming your subscription. This may take a moment.`
- The page checks again on its own, every 3 seconds for up to 60 seconds.

**Other states.** `Opening checkout…`, unavailable plans and the error `Notice` behave as today. `Current plan` and hidden lower plans behave as today, and an active trial counts as the current plan.

**Narrow widths.** At 360 px each trial button fits its pricing column without clipping or wrapping past two lines. The trial line under each price wraps inside the column.

### `/billing`

**Returning from checkout (`?paid=1`).** The confirmation flow stays the same whether the purchase was a trial or a paid plan:

| State | What shows |
|---|---|
| Pending | Polar has not yet reported an active trial or subscription. A `Notice` (tone `info`, `role="status"`) reads `We're confirming your subscription. This may take a moment.` The page checks again every 3 seconds for up to 60 seconds. The Current plan card shows its skeleton, and no plan or checkout button is offered. |
| Confirmed, trial | Success `Notice`, `role="status"`: `Your trial has started. We're looking for new posts now.` |
| Confirmed, paid | Success `Notice`, `role="status"`: `Your plan is active. We're looking for new posts now.` |
| Still not confirmed after 60 seconds | Neutral `Notice`: `Your payment is still being confirmed. You don't need to pay again. We'll update this page when it's done.` Secondary action: `Check again`. The account stays in the pending state for 15 minutes, so both plan pages keep their buttons disabled with the pending reason. |

**Polar unavailable.** This covers any page, including the pending state. An error `Notice` reads: `We couldn't reach our payment provider. Your current access isn't affected. Try again in a moment.` Action: `Try again`. A known active trial or plan is still shown and still works. No checkout button is offered while the state is unknown.

**Current plan card.**

| State | Badge | Details | Notice above the card |
|---|---|---|---|
| Trial | `Trial` (tone `info`) | `Trial ends`: {date}. `First payment`: {amount} on {date} | none |
| Trial cancelled | `Trial` | `Ends`: {date} | neutral: `Your trial is cancelled. Your feed keeps working until {date}, and you won't be charged.` |
| Active | none, as today | `Next payment`: {amount} on {date} | none |
| Plan cancelled | none | `Ends`: {date} | neutral: `Your plan is cancelled. Your feed keeps working until {date}.` |
| Payment failed | `Payment due` (tone `error`) | `Ends`: {date} | error: `We couldn't charge your card. Update it by {date} to keep your feed running.` |
| No plan, check unused | none | Body: `You don't have a plan yet. Run a free check to see what earsburning finds.` | Actions: `Run free check` and `Choose a plan` |
| No plan, check used | none | Today's body: `You don't have a plan yet. Starter is $19 / month, Pro is $39 / month.` followed by the trial-eligibility note | Trial-eligible: `Compare plans`. Not eligible: `Choose a plan`. |

In the Trial, cancelled, Active and Payment failed states, a secondary `Manage subscription` opens the Polar customer portal in a new tab, with visually hidden `(opens in a new tab)`. If the portal fails to open, an error `Notice` reads `We couldn't open your subscription settings. Try again in a moment.`

Loading and load errors keep the existing skeleton and `We couldn't load your billing details.`

**Keyboard and screen reader.**

- Badges carry text, not only color.
- After a status changes, the status notices are read once.
- Disabled plan buttons stay focusable and announce the pending reason.

**Mobile.** At 360 px the pricing table keeps its #238 mobile layout, and the `/billing` details stack as they do today. In dark theme, primary buttons use the light primary key.

## Screen `trial-reminder-email`

**Where and who.** One email, 2 days before a trial's first charge, to the sign-in address. It is not sent if the trial was cancelled first. It uses the existing sender and the plain single-column layout of the sign-in code email, with text and HTML parts.

- Subject: `Your earsburning trial ends on {date}`
- Text:

  ```
  Your 7-day earsburning trial of {plan} ends on {date}.

  On that day we'll charge {amount} to the card you added, and then {amount} every month.

  To keep looking for new posts, you don't need to do anything.
  To stop before you're charged, cancel from your billing page: {app URL}/billing

  If earsburning finds no post that fits your product in your first paid month, reply to this email and we'll look into a refund.
  ```

- HTML: the same paragraphs. The billing URL is a link labeled `your billing page`. The amount and the date are in bold.
- All values are escaped. The email has no tracking pixels and no other links.
