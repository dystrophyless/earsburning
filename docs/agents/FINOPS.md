# Orchestrator FinOps

Real runs of the Python graph orchestrator. Figures come from the private run ledgers (`.runs/issue-N.sqlite3`, kept out of Git) and from [offline-trace.json](offline-trace.json). Every `$` value is a **planning estimate**, not a bill. The graph multiplies the tokens a CLI reports by the rate recorded in the run (`estimated: true`, see [GRAPH.md](GRAPH.md)). Two rate sets appear: per-class rates for #76 and #88 (input $4, cache read $0.2 or $0.4, cache write $8 or $5, output $20 per million tokens) and a flat $10 per million tokens for #129 and #134.

## Runs

| Run | Outcome | Tokens | Est. USD | Retries | Notes |
|---|---|---|---|---|---|
| [#51](https://github.com/dystrophyless/earsburning/issues/51) | Stopped `budget_exhausted` at PM | 438,849 | $4.39 flat | not recorded | From [HANDOFF](../HANDOFF.md). The ledger was not kept. |
| [#68](https://github.com/dystrophyless/earsburning/issues/68) | PM passed, stopped at engineering review; fixed by #71 | not recorded | not recorded | not recorded | From [HANDOFF](../HANDOFF.md). No ledger was kept. |
| [#76](https://github.com/dystrophyless/earsburning/issues/76) | QA PASS, [PR #84](https://github.com/dystrophyless/earsburning/pull/84) merged | 997,209 | $2.02 | 0 | 12.7 min wall clock. |
| [#88](https://github.com/dystrophyless/earsburning/issues/88) | Stopped at PM: `JSONDecodeError`, no PR | 524,486 | $7.83 | 0 | 4.6 min. Spend was above its $3 limit and the 500,000 token limit. |
| [#129](https://github.com/dystrophyless/earsburning/issues/129) | QA PASS after 2 QA failures, [PR #162](https://github.com/dystrophyless/earsburning/pull/162) open | 9,959,920 | $99.60 flat | 2 (4 attempts at the busiest stage) | 241.5 min wall clock including operator recoveries. |
| [#134](https://github.com/dystrophyless/earsburning/issues/134) | QA PASS, [PR #135](https://github.com/dystrophyless/earsburning/pull/135) merged | 2,767,775 | $27.68 flat | 2 (3 attempts at the busiest stage) | 87.3 min. |
| [offline-trace.json](offline-trace.json) | Offline fixture with scripted agents | 0 | $0.00 | 1 (one QA failure returned to Dev) | 8 events. Proves routing and retry, not cost. |

The #129 and #134 totals include their earlier stopped attempts, which the operator resumed from the same ledger. The `issue-129-before-*` and `issue-134-before-*` snapshots are earlier states of the same ledgers and are not added again.

## Per stage

Tokens and estimated USD summed over every attempt of the stage. `Review` is the consistency review.

| Run | Intake | PM | Review | Dev | QA |
|---|---|---|---|---|---|
| #76 | 79,316 / $0.18 | 237,461 / $0.45 | 150,870 / $0.34 | 413,140 / $0.69 | 116,422 / $0.37 |
| #88 | 143,443 / $0.21 | 381,043 / $7.62 | not reached | not reached | not reached |
| #129 | 38,362 / $0.38 | 5,561,828 / $55.62 | 255,384 / $2.55 | 3,918,459 / $39.18 | 185,887 / $1.86 |
| #134 | 37,588 / $0.38 | 1,364,583 / $13.65 | 80,400 / $0.80 | 1,237,585 / $12.38 | 47,619 / $0.48 |

## Reading the numbers

- Cost per delivered feature: #76 about $2, #134 about $28, #129 about $100. #88 produced no PR for $7.83.
- PM planning dominates the large runs: 56 percent of #129 and 49 percent of #134. #129 spent nine PM attempts before a plan passed. The chat process of [#166](https://github.com/dystrophyless/earsburning/issues/166) now handles new work and does not write these ledgers.
- The two sets of rates make #76 and #129 not directly comparable. $/feature differences partly reflect the flat $10 rate.
- Missing: #51 and #68 per-stage cost and retries, and real invoices. Compare these estimates with the provider invoice before relying on them for pricing.
