UI: required

# Plan for #50: Brand Signals share and mood

Screen: **S1** in `ui-spec.md`, all states. The approved view (`app/src/views/BrandSignalsView.tsx`) and the three components `ShareBand`, `MoodColumn` and `PhoneSignalSummary` are already on the branch. The work left is the data, the wiring, the listed component fixes, the tokens and the design rules.

## 1. Approach and order

| Wave | Who | Work |
|---|---|---|
| 1 | Dev `ds-tokens-rules`, Dev `ds-components` (disjoint files) | Tokens, design rules, component and `Tabs` fixes |
| 2 | **Designer follow-up**, not a Dev card | Remove overrides and raw sizes from Designer-owned files |
| 3 | Dev `signals-server` | New response |
| 4 | Dev `signals-app`, after `signals-server` | Container wiring, API contract, browser scripts |

Waves 3 and 4 are committed together, so the branch never holds a new server with the old screen. `signals-app` runs the built app and `e2e_affect.py` against the real server code, so it needs `signals-server` first.

**Ownership.** `ui-spec.md` says Dev removes the overrides from `brand-signals.css`, and one change also edits `BrandSignalsView.tsx`. The role rules forbid listing those files on a Dev card, so wave 2 goes to the Designer. The gate then requires a fresh Design Critic run after the Designer.

## 2. Server (`discover/signals.py`)

**Package marker.** `signals-server` also adds an empty `discover/__init__.py`. Without it, the gate's import check runs `signals.py` as a script, and its relative imports fail. Loading by `python -m discover`, test discovery, CI and the server image stays the same.

**Search.** `search(name, since, until=None)`.
- The current window is `created_at_i > since`, with `since = now − 30 days`.
- The previous window is `created_at_i > since − 30 days, created_at_i <= since`.
- `collect` calls `fetch(name, since)` for the current window and `fetch(name, since − 30 days, since)` for the previous one. One `now` is used for all calls.
- Both windows use the same whole-word filter and the same 100-result limit.

**Names.** The founder's product comes first, then competitors in list order. Drop competitors that repeat by `_name_key`, because profile lists are not re-validated.

**Posts.**
- Include every post that names any listed name, the founder's included. Remove `FEED_MAX`.
- Deduplicate by post id within each name and across names.
- Matching stays per search, as today. A post is matched to a name only when that name's search returned it.
- Build `about[name].excerpt = passage(body, name)` for each matched name.

**Totals.**
- `count` is the number of distinct listed posts matched to the name.
- `capped` is `total > len(hits)`.
- `share` is `100 * count / sum(counts)`, or 0 when the sum is 0. Do not pre-round it; the view rounds.
- `change` is current minus previous. Omit the key when either window is capped or the previous fetch failed.
- `all_competitors.count` is the number of distinct posts naming at least one competitor.
- `all_competitors.capped` is true when any competitor is capped.
- `all_competitors.change` compares distinct posts in both windows. Set it only when there is at least one competitor and every competitor has a `change`. With an empty list, omit the key.
- `all_competitors.moods` uses each post's first matched competitor in list order.

**Failures.**
- A current-window failure keeps today's behavior: `stale` with the previous result whole, or `unavailable`.
- Previous-window calls run after all current ones succeed. Each failure is caught per name and only removes that change.
- Both catches also include `http.client.HTTPException`. A truncated reply would otherwise end the thread with `running` stuck at true.

**Judging.**
- `Signals.judged[account]` is a per-account dict: `(post_id, _name_key(name)) -> (mood, posted)`.
- When `get` starts a refresh, it takes that dict with `setdefault` under the existing lock and hands the dict itself to the run. The run reads and writes only that object, under the lock, and never looks the account up again.
- `forget(account)` pops both the cache entry and the dict. A run still in flight then writes into a detached dict and cannot recreate the account.
- Each refresh takes the pairs that are listed and not in the store, newest post first, at most 100. It sends them in **one** model request, keyed by batch index.
- The founder's and competitors' pairs compete equally.
- Only labels in `TONES` for ids in the batch are stored.
- Pairs without a stored label use `tone_by_rules` on title plus that name's excerpt, with `by: "rules"`.
- The store survives competitor and product edits. Prune only entries whose post is older than 30 days.

## 3. Interface: `GET /api/discover/signals`

Status codes 401, 403 and 404 are unchanged. `counts`, `items`, `partial` and `SignalCount` are removed.

```
Signals       { brand, competitors[], window_days, state, checked, refreshing,
                products: SignalProduct[],      // founder first; [] while there is no result
                all_competitors: SignalTotals,  // zeros while there is no result
                posts: SignalPost[] }           // newest first
SignalMoods   { positive: int, neutral: int, negative: int }
SignalTotals  { count: int, capped: bool, change?: int, moods: SignalMoods }
SignalProduct = SignalTotals + { name: string, own: bool, share: number }
SignalPost    { id, title, platform, community, url, posted, author?, reactions?, responses?,
                matched: string[], about: { [name]: SignalAbout } }
SignalAbout   { mood: "positive"|"neutral"|"negative", by: "ai"|"rules", excerpt: string }
```

`docs/specs/openapi.yaml` is the source of truth. Regenerate `app/src/generated/openapi.ts` with `npm run gen:api`.

## 4. App wiring

**`app/src/api.ts`:** export `Signals`, `SignalProduct`, `SignalTotals` and `SignalPost`. `Tone` becomes the `mood` type of `SignalAbout`.

**`app/src/screens/Signals.tsx`:** keep fetching, polling and `CompetitorsDialog`. Delete `MentionComparison`, `Mentions` and `MentionPost`. Render `BrandSignalsView`.

| Condition | View props |
|---|---|
| First load, or `state: "pending"` with no failed poll | `loading` |
| 404 | `no-product` |
| First request failed, or a poll failed while `pending` | `error` with the message |
| `state: "unavailable"` | `unavailable` |
| Otherwise | `ready`; `stale` is `state === "stale"` or the last poll failed |

- Map `capped` to `lowerBound`, `all_competitors` to `allCompetitors`, and `posted` to `minutes` with `minutesSince`.
- A failed poll must create a new load object, and the polling effect must depend on it. Today one failed poll stops polling.
- Ignore a response when a newer request has started, so an older competitor list cannot overwrite a saved one.
- Pass `onManageCompetitors` only when data exists. `onRetry` refetches.
- Keep the view mounted across polls, so the selection survives. The view already falls back to "All competitors" when a selected name is removed.

**`app/src/app.css`:** remove the rules only the deleted markup used: `.signals-body`, `.signals-compare-skeleton`, `.signals-rows`, `.signals-row`, `.signals-cols`, `.signals-name`, `.signals-owner`, `.signals-num`, `.signals-bar`, `.signals-dot`, `.bar-*`, `.signals-period` and `.signals-note`.

**Other files:**
- `app/e2e_affect.py`: the heading `Competitor mentions` becomes `Mentions`.
- `app/e2e_groups.py`: the stub uses the new response shape.
- `docs/HANDOFF.md`: update the Brand Signals row.
- `docs/specs/PRD.md`: the "Competitor tracking" row still says trends and sentiment are outside V1. Update it (card `signals-server`).

## 5. Design system

**Tokens** (`tokens.css`, `DESIGN.md`):

| Token | Value |
|---|---|
| typography role `section`: `--type-section-size` / `-line` / `-track` | `1.375rem` / `1.75rem` / `-0.02em` |
| `--aside` | `320px` |
| `--measure-quote` | `32.5rem` |
| `--measure-title` | `36.5rem` |
| `--skeleton-post` | `213px` |
| `--skeleton-post-phone` | `265px` |
| `--hairline` | `1px` |

`ShareBand` keeps its `--sb-section-*` names as aliases of the `section` tokens.

**Components:**

| File | Change |
|---|---|
| `ShareBand` and its CSS | `.share-band-band { max-width: none }` |
| same | `.is-others .share-band-block { box-shadow: inset 0 0 0 1px var(--field-border) }` |
| same | Each main button's hidden mood text becomes `.share-band-moods` with three items. Keep the approved copy with commas. Visible below 1160 px: meta type, column gap `--space-sm`, left padding `--space-md`, muted, non-zero positive `--success`, non-zero negative `--error`. From 1160 px it is visually hidden but still read. |
| `PhoneSignalSummary` and its CSS | `disabled={!count && selectedMood !== mood}`, `aria-pressed={selectedMood === mood}`, pressed state adds `box-shadow: inset 0 0 0 2px var(--ink)` |
| `Tabs` | `TabItem.count?: number \| string` |

**Design rules (criterion 10).** Add to `DESIGN.md` under Layout: on analytics screens, bands, charts, tables and their headings sit directly on the page background, with no tray around cards, charts or tables. A card is used only for a post or an empty or error state, and no highlight sits behind product names. Scope the "Tray + card" paragraph and the matching "Do" line to exclude these screens. Add a Decisions Log row. Make the same exception on the tray–card line in `design-system/AGENTS.md`.

## 6. Designer follow-up (wave 2)

- `BrandSignalsView.tsx`: pass `` `${count}+` `` as the `All` tab count when the total is a lower bound. Remove the `is-capped` and `mood-<filter>` classes.
- `brand-signals.css`: remove the whole override block and the `.share-band-hit > .visually-hidden` rule. Replace the `--bs-*` values and the `1px` offset with the tokens.
- Refresh the screenshots, add a revision log row, and run typecheck, `build:prototype` and `snap`.
- The coloured, separate mood items differ from the approved pictures, which showed one muted line. The approved `ui-spec.md` already requires the change.

## 7. Invariants

- **Identity:** a post is `hn:<objectID>`. A judgment is (account, post id, casefolded name), never title or text.
- **Counts:** for each product, `count` equals the posts with that name in `matched`, and equals the sum of its moods.
- **Ordering:** a late run for an old product or list writes results only into its discarded entry. Its judgments stay in the same account's dict. After `forget`, both are detached and nothing returns.
- **Recovery:** a restart loses results and judgments, and they are rebuilt. A failed or partial model reply leaves pairs unjudged for the next refresh.
- **State:** `pending` goes to `ready` or `unavailable`; `ready` goes to `stale` and back. Posts and numbers are replaced together.
- **Egress:** Hacker News receives the product and competitor names, as today. The model receives public post text and one name, now including the founder's own mentions. Responses go only to the session's account. Nothing new is logged.
- **Call budget per refresh (15 minutes):** at most 2 × 16 = 32 searches and 1 model request of at most 100 pairs.

## 8. Risks

- A tab still running the old app after release reads fields that no longer exist. Its Signals screen fails until reload. This is accepted; no compatibility fields are kept.
- A large account gets a response of a few MB on each poll, including the 3-second polls while refreshing.
- Popular names exceed 100 results per 30 days (a live query for "Notion" returned 539), so their change is never shown. This follows the spec.
- The first load now needs twice as many searches.

| Unknown | Owner (task-id) | Verify before | Fallback if unproven |
|---|---|---|---|
| 1,600 post cards render and re-render acceptably | `signals-app` | QA pass, with a local 1,600-post fixture | Designer revision adds `content-visibility` or reveals posts in steps |
| The model returns 100 labels within the current 4,000-token output budget | `signals-server` | Not provable without a paid call; same batch size as today | Wording estimate, marked as such, and retried next refresh |
| The search rate limit holds with doubled requests under real traffic | `signals-server` | pending live | A previous-window failure drops the change; a current failure shows `stale` |

## 9. Verification

**Assertions that change because criteria remove the old behavior:**
- `test_signals.py`:
  - `test_counts_share_and_feed`: founder-only post `hn:1` is now listed; `counts`, `items` and `partial` are replaced.
  - `test_no_mentions_share_zero`: new shape.
  - `test_cache_and_failure`: two searches per name.
  - `test_tones_from_model_with_rule_fallback`: judged per (post, name).
  - `HttpTests`: post ids.
  - The fakes accept `until`.
- `test_signals_owner.py`: the founder's post is listed, and `searched` records current-window calls only.
- `share-band.test.mjs`: the assertion for the hidden `, 6 positive, …` text now checks `.share-band-moods`.

| Criteria | Proof |
|---|---|
| 1, 2, 14 | Server tests for share and change (uncapped, capped, previous window failed); existing component tests; QA with 15 competitors |
| 3, 4, 5, 11, 12 | Behavioral server test with founder-only, shared and two-competitor posts, plus the count invariant; QA clicks each product and mood |
| 6, 8 | QA in the real app at 1440×900, 390 and 320 px, light and dark, against the S1 screenshots |
| 7 | Component test: an active mood with count 0 stays pressed and enabled; QA at 390 px |
| 9 | HTTP test with two accounts: separate posts and judgments, and signed-out 401; `forget` during a running refresh leaves no judgments for the account |
| 10 | Review of the `DESIGN.md` diff; token drift test |
| 13 | More than 100 posts are all returned; a capped name is marked |
| 15 | Zero-product and empty-list server tests, with no `all_competitors.change` for an empty list; QA states `zero`, `empty` and `no-competitors` |
| 16 | A second refresh that fails returns the same `products` and `posts` with `stale`; QA blocks a poll |
| Cost rules | Two refreshes send no pair twice; one request per refresh with at most 100 pairs; a competitor edit keeps labels |
| Contract | `search` against `fixtures/hn-search-window.json`: both date bounds in the request, hits parsed |

**Commands:**
- `python -B -m unittest discover -s discover -p "test_*.py"`
- `npm test`, `npm run build` and `npm run verify` in `design-system/`
- `npm run typecheck` and `npm run build` in `app/`
- `sh app/scripts/check-api-types.sh` and `python docs/specs/check_openapi.py`
- `python -B app/e2e.py`, `app/e2e_affect.py` and `app/e2e_groups.py` (CI runs only the first)

**Budget:** 16 criteria, 4 Dev cards and about 14 production files, within the limits.
