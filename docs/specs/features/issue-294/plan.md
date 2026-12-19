UI: required

## Approach

All changes are in the frontend. The backend already accepts what this feature needs:
- Profile save (`PUT /api/discover/profile`) takes up to 15 founder-sourced competitors of 1–80 characters. It rejects duplicates by `casefold()` (`discover/profile.py` `LISTS`, `_clean`).
- Brand Signals reads the confirmed profile's competitors when the founder has not edited the list. It drops any name whose key equals the product's key (`discover/signals.py` `_name_key` = whitespace-collapse + `casefold()`, `_other_competitors`; `discover/__main__.py` `competitors()`).

On step S3, the client applies the same rules as `signals.clean_names`, and it applies them again at confirmation. A list that S3 accepts therefore stays complete on `/signals`.

This implements the approved screen `onboarding-s3-add-competitor` in `docs/specs/features/issue-294/ui-spec.md`. It adds one guard for a product-name conflict, which needs the owner's confirmation (see the top note).

### Name rules module (`app/src/competitor-names.ts`, new)

This is a pure TypeScript module with no React and no syntax that Node cannot strip, so `tsc` and `node` (Node 22.18+ strips TypeScript types by default) can both import it.

- **`tidyName(text: string): string`** splits on exactly Python's `str.split()` whitespace and joins with one space. That whitespace is:
  - `\t \n \v \f \r`, `\x1c`–`\x1f`, space, `\x85`, `\xa0`
  - `\u1680`, `\u2000`–`\u200a`, `\u2028`, `\u2029`, `\u202f`, `\u205f`, `\u3000`

  It is used instead of JavaScript `\s`, which also matches `\ufeff` but misses `\x1c`–`\x1f` and `\x85`.
- **`foldName(text: string): string`** returns `tidyName(text).toLowerCase().toUpperCase().toLowerCase()`.
  - The first `toLowerCase` sends capital sharp s (U+1E9E) to `ß`. `toUpperCase` then expands `ß`, `ſ`, ligatures and iota-subscript forms the way full case folding does, and the last `toLowerCase` normalizes the result. So `STRAẞE`, `Straße` and `STRASSE` all give `strasse`.
  - Exact equality with Python `casefold()` cannot be promised, because the browser's and Python's Unicode versions differ. The guarantee is the safe direction: **two names that Python's `casefold()` treats as equal are always equal under `foldName`**. The client therefore never accepts a duplicate or product-name match that the server or Brand Signals would reject or drop.
  - In the other direction, the client may be stricter for a few rare pairs. For example, Turkish dotless `ı` and `i` are distinct to `casefold()` but equal here, so such a name is refused as a duplicate. This is accepted and stated in Risks.
- **`nameLength(text: string): number`** returns `Array.from(text).length`, which counts code points like Python `len`.
- **`COMPETITOR_NAME_MAX = 80` and `COMPETITORS_MAX = 15`** carry a comment that they mirror `discover/signals.py`.
- **`competitorNameError(raw: string, product: string, selected: readonly string[]): string | null`** applies the rules in this order:
  1. The tidied name is empty: "Enter a competitor name."
  2. `nameLength > 80`: "Use at most 80 characters."
  3. `foldName(name) === foldName(product)`: "That's your product. Enter a competitor's name."
  4. The fold matches an entry in `selected`: "`<name>` is already selected."
  5. `selected.length >= 15`: "You can track at most 15 competitors. Remove one to add another."

  It returns `null` when the name is valid.

### S3 layout (`app/src/screens/Onboarding.tsx`, `app/src/app.css`)
- **Suggested group:** it renders under the same condition as before, when the status is neither `empty` nor `failed`.
- **`empty` notice:** it keeps only the title "No competitors found".
- **`failed` notice:** it keeps the title "Competitor search didn't finish". Its body becomes "You can still start your feed."
- **Selected group:** it renders in every status. When it is empty, the text depends on `suggestions.length > 0`, not on the status:
  - With suggestions: "Nothing selected yet. Tap a suggestion or type a name to add it."
  - Without suggestions: "Nothing selected yet. Type a name to add it."
- **Product-name conflict (new):** a derived `productConflict` holds the first selected chip with `foldName(chip.name) === foldName(profile.product)`. When one exists, a paragraph in the existing field-error style appears under the Selected chips, with `role="alert"` and an id such as `${uid}-conflict`. It reads "`<name>` matches your product's name. Remove it to save." It disappears as soon as the chip is removed or the product name changes.
- **Add row:** a row with class `onboarding-add` sits under Selected in every status. It holds the design-system `TextField` labeled `Add a competitor` and a `Button` labeled `Add` (`type="button"`) beside it. It is a flex row that wraps on narrow screens.
- **Header lead text:** unchanged.

### State and logic (`Onboarding.tsx`)
- **Chip type and state.** `selectedCompetitors` becomes `SelectedCompetitor[]`, where `SelectedCompetitor = CompetitorSuggestion & { typed?: true }`. A typed chip is `{ name, url: "", typed: true }`. `safeHttpUrl("")` returns `null`, so `Chip` renders plain text without a link. React escapes the text, and no HTML or URL is built from the input. New state: `competitorInput`, `competitorError` and a `competitorField` ref. Each chip's remove button gets a stable `data-remove` value so the code can focus it.
- **`addTypedCompetitor()`.** It runs on an `Add` click and on Enter. It calls `competitorNameError(competitorInput, profile.product, selectedCompetitors.map(c => c.name))`.
  - On an error: set `competitorError`, call `announce(error)`, keep the text and focus the field.
  - On success with `name = tidyName(input)`: if a visible suggestion has `foldName` equal to the name's, call `selectCompetitor(suggestion)`, which keeps the link and calls `markEdited()`. Otherwise append the typed chip and call `markEdited()`. In both cases, then clear the input and error, keep focus in the field and call `announce("<name> added.")`.
  - `markEdited()` makes a new draft ask "Replace your edited profile?" instead of silently discarding typed names, and typed names survive Back.
- **Enter key.** On Enter with `!e.nativeEvent.isComposing`, call `preventDefault()` and add. Enter never submits the form. The `isComposing` check stops an Enter that confirms IME composition (input-method editor, used for languages like Japanese or Chinese) from adding a half-typed name.
- **Editing the field.** `onChange` clears `competitorError`.
- **Removing a chip.** `unselectCompetitor` returns an item to the suggestions only when it is not `typed`. It calls `markEdited()`.
- **Tapping a suggestion.** At 15 selected, `selectCompetitor` refuses the tap, shows the limit error under the field and announces it.
- **Saving.** `submitProfile` checks `productConflict` first. If there is one, it sends no request and focuses that chip's remove button, then returns. The conflict message's `role="alert"` already announced it when it appeared, so the save does not announce it again. Otherwise it maps every selected chip to `{ text: c.name, source: "founder" }`. Text still in the input is not saved.
- **Rule source.** All comparisons in this screen use `foldName` and `tidyName` from the module, so there is no local `toLowerCase` comparison for competitor names. `sameCompetitor` keeps its URL comparison and compares names with `foldName`.
- **New draft.** The reset after a new draft also clears the input and the error.

## Files
- `app/src/competitor-names.ts` (new): the name rules module.
- `app/src/screens/Onboarding.tsx`: the S3 layout, state, add logic and conflict guard.
- `app/src/app.css`: the `.onboarding-add` row style.
- `app/test_onboarding_add_competitor.py` (new): Playwright tests against the built app.
  - The docstring states the invocation: run `npm --prefix app run build`, then `python -B -m unittest discover -s app -p "test_onboarding*.py"`.
  - It imports only `draft_payload`, `READY_DRAFT`, `COMPETITORS` and `StaticApp` from `app/test_onboarding.py`.
- `app/test_competitor_names.py` (new): compares the module against Python's own rules by running `node` as a subprocess. It needs no build or browser.
- `discover/test_onboarding_typed_competitors.py` (new): the server round-trip test for criterion 14.

There are no backend, API type or design-system changes.

## Shared interfaces
- **Profile save:** `PUT /api/discover/profile` (`app/src/api.ts` `saveProfile`, `do_PUT`) is unchanged. `competitors: { text: string; source: "founder" }[]` holds 0–15 items of 1–80 code points with no `casefold()` duplicates. A violation returns 400, which the existing `saveFailure` notice shows.
- **Brand Signals:** `GET /api/discover/signals` is unchanged. Its `competitors` list is the confirmed list minus names whose `_name_key` equals the product's.
- **`app/src/competitor-names.ts` exports:**
  - `tidyName(text: string): string`
  - `foldName(text: string): string`
  - `nameLength(text: string): number`
  - `competitorNameError(raw: string, product: string, selected: readonly string[]): string | null`
  - `COMPETITOR_NAME_MAX`, `COMPETITORS_MAX`
- **Design-system components:** `Chip` and `TextField` are used as they are.

## Risks and edge cases
- **Product renamed after typing.** S2 can rename the product to match a selected chip, whether typed or tapped. S3 then shows the conflict error, and Save sends nothing until the chip is removed. So Brand Signals never silently drops a confirmed name.
- **Case folding.** Exact `casefold()` equality across Unicode versions is impossible. The exhaustive test enforces the safe direction over every code point: equal under `casefold()` means equal under `foldName`. Pairs where the client is stricter, such as `ı` and `i`, are refused as duplicates. This is accepted, because the server would accept them and refusing is the conservative choice.
- **Length.** Counting code points means 79 ASCII characters plus one emoji (81 UTF-16 units, 80 code points) is accepted, exactly as the server counts. A name like "é" typed as `e` plus a combining accent counts as 2 in both client and server.
- **Whitespace.** `tidyName` uses Python's whitespace set, so trimming and collapsing match the server. The exhaustive test checks this.
- **Existing tests.** `app/test_onboarding.py` checks only the `failed` title, which is kept. Existing tests are not modified.
- **Text left in the field on save** is not saved, as the UI spec defines.
- **`not_run` without suggestions** still shows the earlier "All suggestions selected." line under Suggested. That predates this change.

## Verification

Run these commands:
- `npm --prefix app run build`
- `python -B -m unittest discover -s app -p "test_onboarding*.py"`
- `python -B -m unittest discover -s app -p "test_competitor_names.py"`
- `python -B -m unittest discover -s discover -p "test_*.py"` (the CI form; `discover/` is not a package)

The node subprocess needs Node 22.18+, which matches CI's `node-version: '22'`. If the local `node` is older, the test is skipped with a clear message.

| Criterion | Check |
| --- | --- |
| 1–3 | Playwright, with `found`, `empty`, `failed` and `not_run` drafts: the field and `Add` button are visible, and "later in Product" is absent from the competitors card. In `not_run` with no suggestions, the empty-selected text is exactly "Nothing selected yet. Type a name to add it." |
| 4–5 | Playwright: Enter adds a chip with no link, clears the input, stays on S3 and sends no save request. The same holds with the `Add` button. |
| 6 | Playwright: a removed typed chip disappears and does not appear under Suggested. |
| 7 | Playwright: " f5bot " gives one Selected chip linking to `https://f5bot.com`, and the suggestion leaves Suggested. |
| 8–9 | Playwright: spaces only are rejected. 81 ASCII characters are rejected with a message containing "80". 79 ASCII characters plus one emoji (80 code points) are accepted. |
| 10 | Playwright: the product name in different letter case is rejected. A product named `STRASSE` rejects a typed `Straße`. |
| 11 | Playwright: `STRAẞE` (U+1E9E) followed by `strasse` rejects the second as already selected. |
| 10–11, exhaustive | `app/test_competitor_names.py` runs `node`, imports `app/src/competitor-names.ts` and prints `foldName` for every code point outside the surrogate range. Python groups the code points by `chr(c).casefold()` and asserts that each group has exactly one `foldName` value. It also asserts `foldName("STRAẞE") == foldName("strasse")` and that `nameLength` equals Python `len` for the emoji case. Finally, for every code point, it asserts that `tidyName` treats it as whitespace exactly when `str.isspace()` does. |
| 12 | Playwright: with 15 selected, a 16th, typed or tapped, is refused with a message containing "15". After removing one, adding works again. |
| 13 | Playwright: the `PUT /api/discover/profile` payload holds the typed and tapped names with `source: "founder"`. |
| 14 | `discover/test_onboarding_typed_competitors.py`: confirm mixed-case founder competitors through `PUT /api/discover/profile`. `GET /api/discover/signals` then returns them in order. |
| 14, regression | Playwright: type `Syften`, go Back, rename the product to `syften`, then Next. The conflict error is visible, and Save sends no `PUT` and focuses the chip's remove button. Remove the chip, and Save sends a `PUT` without it and reaches `/feed`. |
| 15 | Playwright: after a failed add, the error is the field's `aria-describedby` target and is in the live region. A keyboard-only add with Tab, typing and Enter works. |
| 16 | Playwright: saving from `empty` with no competitors reaches `/feed` with `[]`. |

As a manual check, at 1280 px and 375 px wide, the field, button and conflict message sit under the Selected chips in all three states.

No ADR needed: the change stays inside the onboarding screen and a small client helper, and it reuses the existing profile contract and Brand Signals rules.
