# Tasks for #54

Order: wave 1 is `ds-tokens-rules` and `ds-components`. Wave 2 is `signals-server`. Wave 3 is `signals-app`, after `signals-server`. Wave 4 is the Designer follow-up in section 6 of `plan.md`; it is not a card. Waves 2 and 3 are committed together. QA starts after wave 4.

Reused code: each card names commits of the #50 branch. Read a file with `git show <commit>:<path>` and write its content on this branch. Do not cherry-pick or run any other Git write. That code did not finish QA or final review, so check it as new code.

### ds-tokens-rules
- Goal: Add the design tokens that the approved Brand Signals screen (S1) still writes as raw sizes, record the design rule for analytics screens, and stop the narrow-width menu-button rule from applying to Brand Signals. Start from `be5de0e6` for `tokens.css`, `DESIGN.md` and `design-system/AGENTS.md`, change `#50` to `#54`, and add what is listed here beyond it.
  Add these to `tokens.css`, with exactly these names and values:
  - Type role `section`: `--type-section-size: 1.375rem`, `--type-section-line: 1.75rem`, `--type-section-track: -0.02em`. Also add it to the `typography` block of `DESIGN.md` (Inter, weight 500, `fontSize: 1.375rem`, `lineHeight: 1.75rem`, `letterSpacing: -0.02em`), because the token drift test compares the two.
  - Sizes, beside `--sidebar` and `--list`: `--aside: 320px`, `--menu-max: 15rem`, `--measure-quote: 32.5rem`, `--measure-title: 36.5rem`, `--skeleton-post: 213px`, `--skeleton-post-phone: 265px`, `--hairline: 1px`. `--menu-max` is not in `be5de0e6`.

  In `DESIGN.md`:
  - Under Layout, add: on analytics screens, bands, charts, tables and their headings sit directly on the page background, with no tray around cards, charts or tables. A card is used only for a single post or an empty or error state. No highlight sits behind product names.
  - Scope the "Tray + card" paragraph and the "Do keep every action on the tray…" line so they exclude analytics screens.
  - Describe the new sizes, including `--menu-max` (widest feed menu), and add a Decisions Log row dated 2027-01-01 for #54.

  In `design-system/AGENTS.md`, make the same analytics exception on the "tray–card structure" line.

  In `design-system/src/styles/discover.css`, inside `@media (max-width: 680px)`, change only the selectors of the rule `.feed-tools .button, .feed-tools .choice-trigger` to `.feed-tools .button:not(:where(.signals-mentions *)), .feed-tools .choice-trigger:not(:where(.signals-mentions *))`. The menu button has both classes, so both selectors need the exclusion. Keep the declarations and every other rule. Do not edit files under `app/`; later waves consume these changes.
- Files: `design-system/src/styles/tokens.css`, `DESIGN.md`, `design-system/AGENTS.md`, `design-system/src/styles/discover.css`
- Depends: none
- Criteria: 6, 10
- Contracts: none
- Verification:
  - Existing evidence to reuse: `design-system/tests/tokens.test.mjs`, `design-system/tests/contrast.test.mjs`, `npm run verify`
  - Failure or invariant to prove: `DESIGN.md` and `tokens.css` agree on the new type role, no existing rule still asks for a tray on analytics screens, and menu buttons outside `.signals-mentions` keep their narrow-width style.
  - Minimal behavioral scenario: run `npm test`, `npm run build` and `npm run verify` in `design-system/`, and read the `DESIGN.md` and `discover.css` diffs. No new test.
  - Real boundary / fixture required: none

### ds-components
- Goal: Make the component changes for screen S1 listed under "Required implementation changes" in `ui-spec.md`. Use semantic tokens only. Do not edit `app/`.
  `ShareBand` (CSS only; `ShareBand.tsx` does not change):
  - `.share-band-band` gets `max-width: none`.
  - `.share-band-part.is-others .share-band-block` gets `box-shadow: inset 0 0 0 1px var(--field-border)`.
  - Keep the `--sb-section-size`, `--sb-section-line` and `--sb-section-track` names, and set them to `var(--type-section-size)`, `var(--type-section-line)` and `var(--type-section-track)`. Card `ds-tokens-rules` adds those tokens in the same wave.
  - From `be5de0e6`, take only these parts of `share-band.css` and `share-band.test.mjs`. Leave out `.share-band-moods` and its assertions.

  `PhoneSignalSummary` (start from `be5de0e6` for the component, its CSS and its test):
  - Mood buttons use `disabled={!count && selectedMood !== mood}` and `aria-pressed={selectedMood === mood}`.
  - A pressed button, including one whose count is 0, keeps its mood color and can be tapped to clear the filter.
  - The pressed style is `background: var(--tray)` plus `box-shadow: inset 0 0 0 2px var(--ink)`.
  - New, not in `be5de0e6`: pill row scrolling. Export `attachPillRowScroll(row: HTMLElement): () => void` from `PhoneSignalSummary.tsx`, not from `ui/index.ts`. A mount effect calls it on the pill row and returns its cleanup. Its behavior matches `scrollPillRow` in `app/src/views/BrandSignalsView.tsx`:
    - `wheel`, added with `passive: false`: ignore `ctrlKey`, `shiftKey` and `|deltaX| >= |deltaY|`. Multiply `deltaY` by 16 for `deltaMode` 1 and by the row width for `deltaMode` 2. Clamp the new position to the row. If it moves by less than 1 px, leave the event to the browser; otherwise call `preventDefault` and set `scrollLeft`.
    - `focusin`: call `scrollIntoView({ block: "nearest", inline: "nearest" })` on a `:focus-visible` pill.
    - The cleanup removes both listeners.

  `MoodColumn`: move the two `.mood-column-more::after` rules now in `app/src/views/brand-signals.css` into `mood-column.css`, without the `.signals` prefix. The chevron points down when collapsed and up when `[aria-expanded="true"]`.

  `Tabs` (from `be5de0e6`): `TabItem.count?: number | string`, passed through to the segmented control unchanged, so the screen can show a count such as `22+`.

  The view keeps its own wheel listener until wave 4, so the pill row scrolls twice as far until then. This is expected.
- Files: `design-system/src/styles/share-band.css`, `design-system/tests/share-band.test.mjs`, `design-system/src/ui/PhoneSignalSummary.tsx`, `design-system/src/styles/phone-signal-summary.css`, `design-system/tests/phone-signal-summary.test.mjs`, `design-system/src/styles/mood-column.css`, `design-system/tests/mood-column.test.mjs`, `design-system/src/ui/Tabs.tsx`
- Depends: none
- Criteria: 7, 8, 14
- Contracts: none
- Verification:
  - Existing evidence to reuse: `share-band.test.mjs`, `phone-signal-summary.test.mjs` and `mood-column.test.mjs`, with their server-side render and CSS checks.
  - Failure or invariant to prove: an active mood with count 0 is stuck as a disabled button; the wheel traps page scrolling at a row end or takes over zoom or horizontal scrolling; a keyboard-focused pill stays off screen.
  - Minimal behavioral scenario: no existing assertion changes. In the phone test, cover a selected mood with count 0 (enabled and pressed) next to an unselected zero mood (disabled). For the click, call `PhoneSignalSummary(props)` inside a probe component during server rendering, call `onClick` of the `is-negative` button from the returned tree, and check that `onSelect` receives `mood: "all"`. Call `attachPillRowScroll` with a fake row that records listeners and options: a vertical wheel moves it; `ctrl`, `shift`, horizontal and end-of-row wheels are left alone; focus scrolls only a `:focus-visible` pill; cleanup removes the listeners. Extend the existing CSS checks for the `ShareBand` rules and the chevron. Run `npm test`, `npm run build` and `npm run verify` in `design-system/`.
  - Real boundary / fixture required: none; QA checks the wheel and keyboard in a real browser

### signals-server
- Goal: Change `GET /api/discover/signals` in `discover/signals.py` to return per-product totals and every listed post for screen S1. `discover/__main__.py` needs no change. Also add the empty package marker `discover/__init__.py`, and update the "Competitor tracking" row of the PRD: mood and the comparison with the previous 30 days are now in. Start from `2a3e2502` for `signals.py`, `__init__.py`, both test files and `PRD.md`; in the PRD row change `#50` to `#54`.
  Response. `brand`, `competitors`, `window_days`, `state`, `checked` and `refreshing` stay. `counts`, `items` and `partial` are removed with no compatibility fields.
  - `products`: founder first, then competitors in list order; `[]` while there is no result. Each is `{name, own, count, capped, share, change?, moods:{positive,neutral,negative}}`.
  - `all_competitors`: `{count, capped, change?, moods}`; zeros while there is no result.
  - `posts`: newest first, each `{id, title, platform, community, url, posted, author?, reactions?, responses?, matched:[names], about:{name:{mood, by:"ai"|"rules", excerpt}}}`.

  Search:
  - `search(name, since, until=None)` sends `created_at_i>since`, plus `,created_at_i<=until` when given.
  - `collect` uses one `now`: `fetch(name, now − 30d)` for the current window and `fetch(name, now − 60d, now − 30d)` for the previous one.
  - Both windows use the same whole-word filter and 100-result limit.
  - Drop competitors that repeat by `_name_key`.

  Posts and totals:
  - List every post that names any listed name, the founder included. Remove `FEED_MAX`.
  - A post matches a name only when that name's search returned it and it names it as a whole word.
  - Deduplicate by id within and across names.
  - `about[name].excerpt` is `passage(body, name)`. `text` and `body` never reach the response.
  - `count` is the number of listed posts with the name in `matched`, and equals the sum of its moods.
  - `capped` is `total > len(hits)`.
  - `share` is `100*count/sum(counts)` without rounding, or 0.
  - `change` is current minus previous. Omit the key when either window is capped or the previous fetch failed.
  - `all_competitors` counts different posts naming at least one competitor. It is capped if any competitor is. It has a `change` only when there is at least one competitor and every competitor has one; with an empty list the key is omitted. Its moods use each post's first matched competitor in list order.

  Failures:
  - A current-window failure behaves as today: `stale` keeps the previous result whole, otherwise `unavailable`.
  - Previous-window calls run after all current ones succeed. Each failure is caught per name and only drops that change.
  - Both catches include `http.client.HTTPException`.

  Judging:
  - `self.judged[account]` is a dict `(post_id, _name_key(name)) -> (mood, posted)`.
  - When `get` starts a refresh, it takes the dict with `self.judged.setdefault(account, {})` under the existing lock and passes that object to the run. The run reads and writes only that object, under the lock, and never looks the account up in `self.judged` again.
  - `forget(account)` pops the cache entry and the dict, so a run in flight cannot recreate them.
  - Each refresh sends at most one model request with at most 100 listed pairs that are not yet stored, newest post first. Founder and competitor pairs compete equally.
  - Keep `TONE_SYSTEM`, `TONE_CHARS` and `max_tokens=4000`. Items are `{id: batch index as a string, product, text: title + ". " + that name's excerpt}`.
  - Store only labels in `TONES` for ids in the batch.
  - Every other pair uses `tone_by_rules` on the same title and excerpt, with `by: "rules"`.
  - The store survives competitor and product edits. Prune only posts older than 30 days.
  - The account always comes from the caller's session value.
- Files: `discover/signals.py`, `discover/__init__.py`, `discover/test_signals.py`, `discover/test_signals_owner.py`, `docs/specs/PRD.md`
- Depends: none
- Criteria: 2, 9, 11, 12, 13, 16
- Contracts: `contracts.md`, `fixtures/hn-search-window.json` (`$.hits`, `$.nbHits`, `$.hits[*].objectID`, `$.hits[*].created_at_i`, `$.hits[*].author`, `$.hits[*].story_title`, `$.hits[*].comment_text`)
- Verification:
  - Existing evidence to reuse: `test_signals.py` (`fake`, `hit`, `HttpTests`) and `test_signals_owner.py`. The fakes accept `until`.
  - Failure or invariant to prove: numbers disagree with listed posts; a missing comparison is shown as 0; a pair is sent for judging twice; one account sees another's posts or judgments; a forgotten account gets judgments back; a failed refresh mixes old and new.
  - Minimal behavioral scenario: one shared fake with a founder-only post, a post naming founder and competitor, a post naming two competitors, more than 100 posts in total, a capped name and a previous window. Check totals and the count invariant for every product. Check change for uncapped, capped and a failed previous fetch, and that an empty competitor list gives no `all_competitors.change`. Across refreshes (`ttl=0`) with a recording model: one request of at most 100 pairs, no pair sent twice, and judgments kept after a competitor edit. A model that calls `forget(account)` while answering leaves no `judged` entry for the account. A later current-window failure returns the same `products` and `posts` with `stale`. Over HTTP, two accounts get only their own posts and judgments, and a signed-out request gets 401. Assertion changes allowed are those named in section 9 of `plan.md`.
  - Real boundary / fixture required: real HTTP handler and SQLite; `search` against the recorded fixture with `discover.signals.urlopen` replaced, checking both date bounds in the URL.

### signals-app
- Goal: Move the app to the new signals response and render the approved `BrandSignalsView` (S1). Do not edit anything in `app/src/views/` or `app/src/prototypes/`. Start only after `signals-server`. Start from `2a3e2502` for every file below except `app/src/generated/openapi.ts`, which you regenerate.
  Response, written into `docs/specs/openapi.yaml` and regenerated with `npm run gen:api`. Remove `SignalCount`, `counts`, `items` and `partial`. Match what `signals-server` returns.
  - `Signals`: `brand`, `competitors`, `window_days`, `state` (`pending|ready|stale|unavailable`), `checked`, `refreshing`, `products`, `all_competitors`, `posts`.
  - `SignalMoods`: integers `positive`, `neutral`, `negative`.
  - `SignalTotals`: `count`, `capped`, `moods`, optional integer `change`.
  - `SignalProduct`: the `SignalTotals` fields plus `name`, `own`, `share` (number).
  - `SignalPost`: `id`, `title`, `platform`, `community`, `url`, `posted`, optional `author`, `reactions`, `responses`, `matched` (strings), `about` (object keyed by name, values `SignalAbout`).
  - `SignalAbout`: `mood`, `by` (`ai|rules`), `excerpt`.

  `api.ts` exports `Signals`, `SignalProduct`, `SignalTotals`, `SignalPost`, and `Tone` as the mood of `SignalAbout`.

  `screens/Signals.tsx` keeps fetching, polling and `CompetitorsDialog`; delete `MentionComparison`, `Mentions` and `MentionPost`. Map state to view props:
  - First load, or `pending` with no failed poll: `loading`.
  - 404: `no-product`.
  - First request failed, or a poll failed while `pending`: `error` with the message.
  - `unavailable`: `unavailable`.
  - Otherwise `ready`, with `stale` true when `state` is `stale` or the last poll failed.

  Wiring rules:
  - Map `capped` to `lowerBound`, `all_competitors` to `allCompetitors`, and `posted` to `minutes` with `minutesSince`.
  - A failed poll creates a new load object, and the polling effect depends on it, so polling continues.
  - Ignore a response when a newer request has started, so an older competitor list cannot overwrite a saved one.
  - Pass `onManageCompetitors` only when data exists; `onRetry` refetches.
  - Keep `BrandSignalsView` mounted across polls so the selection survives.
  - 401 and 403 stay with the session handling.

  `app.css`:
  - Remove the rules the deleted markup used (`.signals-body`, `.signals-compare-skeleton`, `.signals-rows`, `.signals-row`, `.signals-cols`, `.signals-name`, `.signals-owner`, `.signals-num`, `.signals-bar`, `.signals-dot`, `.bar-*`, `.signals-period`, `.signals-note`).
  - Also remove the `.signals-mentions .choice-trigger` rule inside `@container (max-width: 680px)`; `2a3e2502` still has it. Keep the other `.signals-mentions` rules.

  Other files:
  - `e2e_affect.py`: the heading `Competitor mentions` becomes `Mentions`, and its fake fetch accepts `until=None`.
  - `e2e_groups.py`: the stub returns the new shape, with the founder as the only product and no competitors, so "Add competitors" still shows.
  - `docs/HANDOFF.md`: update the Brand Signals row, with `#54` wherever `2a3e2502` says `#50`.

  Before replying, prove the screen with 1,600 local posts. If it is not usable, report `DESIGN CHANGE NEEDED`; do not change the view. The pill row scrolling twice as far on a wheel is expected until wave 4.
- Files: `docs/specs/openapi.yaml`, `app/src/generated/openapi.ts`, `app/src/api.ts`, `app/src/screens/Signals.tsx`, `app/src/app.css`, `app/e2e_affect.py`, `app/e2e_groups.py`, `docs/HANDOFF.md`
- Depends: ds-tokens-rules, ds-components, signals-server
- Criteria: 1, 3, 4, 5, 14, 15
- Contracts: none
- Verification:
  - Existing evidence to reuse: `app/e2e.py`, `app/e2e_affect.py`, `app/e2e_groups.py`, the type check, `app/scripts/check-api-types.sh`, `docs/specs/check_openapi.py`, and the S1 screenshots.
  - Failure or invariant to prove: the screen reads removed fields, a number differs from the posts listed, a failed poll stops polling or hides the stale notice, or the selection resets on a poll.
  - Minimal behavioral scenario: type check and build pass. Run the app against a local server running the new `discover/signals.py` with fake search data. Choose each product and mood and compare counts with listed posts, with 15 competitors and with none. Block one poll to see the stale notice, then let it recover. Run the three e2e scripts. No new permanent test.
  - Real boundary / fixture required: real local server and built app in Chromium; no live search and no paid model.
