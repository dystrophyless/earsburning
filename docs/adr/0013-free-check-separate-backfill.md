# ADR 0013. The free check is a one-time 30-day backfill stored apart from the polled feed

Status: Proposed. Issue #298. Failure handling superseded by 0018 (#330).

## Context
Accounts without a plan get one free check, plus one rerun after the description or phrases change. The check covers the last 30 days across every source the paid plan watches, including Reddit competitor searches and G2 competitor reviews. It shows up to 20 scored posts, allows 3 AI drafts and starts no polling.

Constraints:
- Frozen accounts must keep their saved posts next to their check results.
- Drafts must survive a rerun.
- A failed rerun must keep showing the previous result.
- The Reddit collector's `collect()` reuses polling watermarks, skips recently read searches, tolerates failed search channels and deletes old collected posts, so it cannot serve as a one-time backfill without corrupting polling state.

## Decision
- Run the check once in a bounded background thread of the web process.
- Take one snapshot of the saved phrases, description, communities and competitors, and use it for every collector.
- For Reddit, use a separate read-only window reader. It pages each channel down to the window start over the Monid transport and the shared daily budget. It has no watermarks, interval skips, health state or database writes, and any channel failure fails the attempt.
- Score candidates with the existing fit check, retried, with results cached in `fit_matches`.
- Store each numbered check in `free_checks`. The row's state is its latest attempt. The last successful row is the shown result.
- Bind the draft allowance to the check ID. Store drafts in `free_check_drafts`.
- The polled `feeds` snapshot and `collected_*` tables are never written by a free check.
- A failed or stale attempt does not count.

## Alternatives
- **Reuse `reddit_collect.collect()` with a fresh transport.** It still reads and writes polling state and can report success with failed channels.
- **Write results into `feeds`.** It overwrites a frozen account's saved posts.
- **Run on the SQS worker.** It changes the queue contract for a rare job that can simply be retried.
- **Keep drafts in the browser.** They are lost across devices and reruns.

## Consequences
Polling state is untouched by free checks, and a failed rerun keeps the earlier result visible. The free check spends the shared Monid budget, and its cost is logged per attempt. A replaced web task turns into a failed attempt that can be retried. Migration 0006 adds `free_checks` and `free_check_drafts`.
