UI: required

## Approach

All changes are in the frontend. The backend already accepts what this feature needs:

- **Profile save** (`PUT /api/discover/profile`) takes up to 15 founder-sourced competitors of 1–80 characters each and rejects duplicates that differ only in letter case (`discover/profile.py` `LISTS`, `_clean`).
- **Brand Signals** reads the confirmed profile's competitors when the founder has not edited the list there. It drops any name equal to the product name (`discover/signals.py` `_other_competitors`, `discover/__main__.py` `competitors()`).

The S3 rules in `Onboarding.tsx` copy `signals.clean_names` on the client, so a list saved during onboarding stays valid on `/signals`.

This implements the approved screen `onboarding-s3-add-competitor` in `docs/specs/features/issue-294/ui-spec.md`.

### S3 layout changes (`app/src/screens/Onboarding.tsx`)
- **Suggested group:** it renders under the same condition as today, when the status is neither `empty` nor `failed`.
- **`empty` notice:** it keeps the title "No competitors found" and loses its body text, so "You can add them later in Product." is gone.
- **`failed` notice:** it keeps the title "Competitor search didn't finish". The body changes to "You can still start your feed." without the "add competitors later in Product" part.
- **Selected group:** it now renders in every status, so typed chips have a place in `empty` and `failed`. When nothing is selected, the text depends on `suggestions.length > 0`, not on the search status. In `not_run` the Suggested group can render with no suggestions.
  - With suggestions: "Nothing selected yet. Tap a suggestion or type a name to add it."
  - Without suggestions: "Nothing selected yet. Type a name to add it."
- **Add row:** a new row sits under Selected in every status. It holds the design-system `TextField` labeled `Add a competitor` and, beside it, a design-system `Button` labeled `Add` (`type="button"`). The row wrapper gets a new `onboarding-add` class: a flex row with the button aligned to the input that wraps on narrow screens.
- **Header lead text:** "…You can change them later in Product." stays unchanged, because the spec and UI spec change only the notices.

### State and logic
- **Chip type:** add a local type `type SelectedCompetitor = CompetitorSuggestion & { typed?: true }` and switch `selectedCompetitors` to `SelectedCompetitor[]`.
  - A typed chip is `{ name, url: "", typed: true }`.
  - `safeHttpUrl("")` returns `null`, so `Chip` renders plain text without a link.
  - React escapes the text. No HTML or URL is ever built from typed input.
- **New state:** `competitorInput: string`, `competitorError: string | undefined` and `competitorField = useRef<HTMLInputElement>(null)`.
- **Comparison key:** a helper `competitorKey(text) = tidy(text).toLowerCase()`. It is used for the product-name rule, the duplicate rule and matching a suggestion.
- **`addTypedCompetitor()`:** it runs on an `Add` click and on Enter, with `name = tidy(competitorInput)`. Rules are checked in this order, and the first failure wins:
  1. Empty name → "Enter a competitor name."
  2. `name.length > 80` (`NAME_MAX`) → "Use at most 80 characters."
  3. Key equals `competitorKey(profile.product)` → "That's your product. Enter a competitor's name."
  4. Key equals the key of an already selected chip → "`<name>` is already selected."
  5. `selectedCompetitors.length >= 15` → "You can track at most 15 competitors. Remove one to add another." The new constant `COMPETITORS_MAX = 15` carries a comment that it mirrors `discover/signals.py`.

  A failure sets `competitorError`, calls `announce(error)`, keeps the text and focuses the field.

  On success:
  - If a visible suggestion has the same key, the existing `selectCompetitor(suggestion)` selects it, which keeps the link and calls `markEdited()`. Otherwise the typed chip is appended and `markEdited()` is called.
  - Either way, the input and the error are cleared, focus stays in the field, and `announce("<name> added.")` runs.

  `markEdited()` marks the step-2/S3 data as the founder's edits. Typed names then survive Back, and a new draft asks "Replace your edited profile?" instead of discarding them silently.
- **Enter key:** `onKeyDown` on the field checks `e.key === "Enter"` and `!e.nativeEvent.isComposing`. It then calls `preventDefault()` and `addTypedCompetitor()`, so Enter in this field never submits the S3 form (criterion 5). The `isComposing` check skips Enter while an input-method editor (IME) is still composing text.
- **Editing the field:** `onChange` updates the text and clears `competitorError`.
- **Removing a chip:** `unselectCompetitor(item)` removes the item. It puts the item back into `suggestions` only when `!item.typed` (criterion 6). It still calls `markEdited()`.
- **Tapping a suggestion:** `selectCompetitor` also enforces the 15-item cap. At 15 it sets the same limit error under the field and announces it, so tapping cannot exceed what the server accepts (criterion 12, "refused").
- **New draft:** the reset that clears `selectedCompetitors` after a new draft (around line 274) also clears `competitorInput` and `competitorError`.
- **Save:** `submitProfile` keeps mapping `selectedCompetitors` to `{ text: c.name, source: "founder" }`, so typed and tapped chips are sent the same way (criterion 13). Text left in the input without being added is not saved.

## Files
- `app/src/screens/Onboarding.tsx`: the S3 layout, state and add logic described above.
- `app/src/app.css`: the new `.onboarding-add` row style, next to the existing `onboarding-*` rules.
- `app/test_onboarding_add_competitor.py` (new): Playwright tests against the built app.
  - It imports only `draft_payload`, `READY_DRAFT`, `COMPETITORS` and `StaticApp` from `app/test_onboarding.py`, never the `TestCase` class, so those tests do not run twice.
  - It copies the small route and launch setup.
  - Its docstring gives the supported invocation `python -B -m unittest discover -s app -p "test_onboarding*.py"` after `npm --prefix app run build`.
- `discover/test_onboarding_typed_competitors.py` (new): a server round-trip test for criterion 14.

There are no changes to the backend, the API types or the design system.

## Shared interfaces
- **Profile save:** `PUT /api/discover/profile` (`app/src/api.ts` `saveProfile`, `do_PUT`) keeps its current body. `competitors: { text: string; source: "founder" }[]` holds 0–15 items of 1–80 characters. The server enforces case-insensitive uniqueness and answers 400 on a violation, which the existing `saveFailure` notice shows.
- **Brand Signals:** `GET /api/discover/signals` is unchanged. Its `competitors` list is the confirmed profile list minus any name equal to the product name.
- **Design-system components:** `Chip` (`href?: string | null`, `onRemove`) and `TextField` are used as they are. `TextField` shows `error` under the field, links it through `aria-describedby` and forwards its ref.

## Risks and edge cases
- **Existing Playwright test:** `app/test_onboarding.py` `test_failed_competitor_search_distinct_from_empty_and_confirmable` checks only the title "Competitor search didn't finish", which is kept. No existing test asserts the removed texts (checked with grep), and existing tests stay unchanged.
- **Product renamed after typing:** a founder can type a competitor, go Back to S2 and rename the product to that same name. The product-name rule runs only when a name is added. Nothing breaks, because Signals already drops a name equal to the product name and the server accepts the list. This is accepted.
- **Unadded text on save:** typed text that was never added is not saved, as the UI spec defines. This is accepted.
- **Case folding:** the client lowercases with `toLowerCase()`, while the server uses Python `casefold()`. They differ only for rare characters such as "ß" against "ss". I chose not to imitate `casefold` on the client. A partial copy (NFKC normalization plus "ß"→"ss") would still differ in other cases and could reject names the server accepts. When the server catches a real duplicate the client missed, it answers 400, and the existing save notice shows it without losing any edits.
- **`not_run` with no suggestions:** it still shows the existing "All suggestions selected." line under Suggested. That behavior predates this change and is left unchanged. The empty-selected text reads correctly there because it depends on `suggestions.length`.
- **IME input:** the `isComposing` check prevents an Enter that confirms an IME composition from adding a half-typed name.

## Verification
Build the app with `npm --prefix app run build`, then run:

- `python -B -m unittest discover -s app -p "test_onboarding*.py"`
- `python -B -m unittest discover -s discover -p "test_*.py"` (the CI form; `discover/` is not a package)

| Criteria | Check |
| --- | --- |
| 1–3 | Playwright, with `found`, `empty`, `failed` and `not_run` drafts: the `Add a competitor` field and the `Add` button are visible, and "later in Product" does not appear inside the competitors card. In `not_run` with no suggestions, the empty-selected text is exactly "Nothing selected yet. Type a name to add it." |
| 4–5 | Playwright types "Syften" and presses Enter. A Selected chip appears without a link, the input is empty, the page is still S3 and no save request was sent. Repeat with the `Add` button. |
| 6 | Playwright removes a typed chip. It disappears and does not appear under Suggested. |
| 7 | Playwright types " f5bot " while "F5Bot" is suggested. There is exactly one Selected chip, it links to `https://f5bot.com`, and the suggestion has left Suggested. |
| 8–11 | Playwright tries spaces only, 81 characters, the product name in different case, and a duplicate in different case. Each time no chip is added, the text stays, an error shows under the field and `aria-invalid="true"` is set. The 81-character message contains "80". |
| 12 | Playwright adds 15 names, then a 16th is refused with an error containing "15". After removing one, adding works again. |
| 13 | Playwright saves with typed and tapped chips. The `PUT` payload's `competitors` equals the expected `{text, source: "founder"}` list. |
| 14 | A new discover test confirms a profile with mixed-case founder competitors through `PUT /api/discover/profile`. `GET /api/discover/signals` then returns those names in order. |
| 15 | Playwright checks that after a failed add the error text is the field's `aria-describedby` target and appears in the live status region. It also performs a keyboard-only add with Tab, typing and Enter. |
| 16 | Playwright saves from the `empty` state with no competitors and reaches `/feed` with `competitors: []`. |

As a manual check, at 1280 px and 375 px wide the field and button sit under the Selected chips in all three states, as on the approved screen.

No ADR needed: the change stays inside the existing onboarding screen and reuses the current profile contract and Brand Signals rules.
