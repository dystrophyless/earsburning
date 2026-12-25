# Starter/Pro pilot results

Experiment `suite-v2` on [earsburning.app](https://earsburning.app), deployed for #36 and recorded for #183. The offer is Starter $19/month or Pro $39/month, optional X at $29 and extra products at $15 each, with $0 due. See the [operations record](../infra/pilot.md) and the [PRD measures](../specs/PRD.md#measurement-and-decisions).

**Snapshot:** aggregate report from `python pilot/ops.py report`, last recorded event 17 Dec 2026 18:41 UTC+5. The window opened with the first qualified visit on 17 Dec 2026 09:48 UTC+5 and was scheduled to end on 31 Dec 2026 09:48 UTC+5. Counting ended before 31 December 2026 because the old data is unreachable; only the figures already recorded here remain. The cohort was capped at 100 qualified visitors.

## Invitations

| Channel | Invitations | Sent (UTC+5) | Qualified visitors |
| --- | --- | --- | --- |
| Hand-distributed personal links | 20 | 17 Dec, from 09:39 | 6 |
| Personal email to founders found in public tool-choice threads | 112 | 17 Dec, 15:51 to 18:13 | 2 |
| **Total** | **132** | | **8** |

No untagged or test opens were counted. QA invitations are stored separately and excluded.

## Funnel

| Step | All | Hand-distributed | Email |
| --- | --- | --- | --- |
| Qualified visitors | 8 | 6 | 2 |
| Saw pricing | 8 | 6 | 2 |
| Clicked a plan | 6 | 6 | 0 |
| Chose a plan | 6 | 6 | 0 |
| Changed options | 3 | 3 | 0 |
| Confirmed a displayed monthly total | 6 | 6 | 0 |

**Pilot intent** (PRD): 6 of 8 qualified visitors confirmed a displayed total. Every confirmation came through a hand-distributed link. Neither email visitor clicked a plan.

## First confirmation per visitor

| Plan | Options | Monthly price | Visitors |
| --- | --- | --- | --- |
| Starter | none | $19 | 2 |
| Starter | X | $48 | 1 |
| Pro | none | $39 | 1 |
| Pro | X | $68 | 1 |
| Pro | two extra products | $69 | 1 |

By plan: Starter 3, Pro 3. With X: 2. With extra products: 1. One visitor later also confirmed a second configuration. Only the first counts.

## Reading

- **No verdict.** Eight qualified visitors are too few for a conversion estimate. The [Discover landing rules](landing-plan.md) (D14.4) give no verdict below 20 qualified visitors, and this report follows the same threshold. These are counts only.
- **Channel matters more than the total.** The hand-distributed links produced all six confirmations. The 112 founder emails produced two visits (1.8%) and no plan click. The snapshot covers only 0.5 to 2.8 hours after each email was sent. Email results are early because replies and visits can arrive over the 14-day window.
- **Recipients of the hand-distributed links are not in a cohort register.** It is not recorded who received them. If any went to team members, classmates or friends, those visits are not qualified in the sense of D14.5 and the 6 of 8 would be overstated. Record each link's cohort before treating these six as founder evidence.
- **Confirmation is priced intent.** It is not an order, signup, payment, reservation or revenue. Each visitor was shown $0 due. Email replies are counted by hand and are not included here.

## Next

1. Record the cohort for each of the 20 hand-distributed links privately and restate the funnel for founders only.
2. Count email replies by hand and report them separately from page events.

No further report will be run for this window because counting ended before 31 December 2026 and the old data is unreachable.
