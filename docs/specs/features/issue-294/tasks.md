### s3-add-competitor
- **Goal:** Revise the branch implementation (HEAD 124719d) of the approved screen `onboarding-s3-add-competitor` to match `docs/specs/features/issue-294/plan.md`. Frontend only: no API, backend or design-system changes.
  - **Create `app/src/competitor-names.ts`.** Use plain types only, so that Node 22.18+ can import it with type stripping.
    - `tidyName`: split on exactly Python's `str.split()` whitespace, then join with one space. The set is `\t\n\v\f\r`, `\x1c`–`\x1f`, space, `\x85`, `\xa0`, `\u1680`, `\u2000`–`\u200a`, `\u2028`, `\u2029`, `\u202f`, `\u205f`, `\u3000`.
    - `foldName(t) = tidyName(t).toLowerCase().toUpperCase().toLowerCase()`.
    - `nameLength(t) = Array.from(t).length`.
    - `COMPETITOR_NAME_MAX = 80` and `COMPETITORS_MAX = 15`, with a comment that they mirror `discover/signals.py`.
    - `competitorNameError(raw, product, selected)`, which checks in this order:
      1. Empty: "Enter a competitor name."
      2. Over 80 code points: "Use at most 80 characters."
      3. Product fold: "That's your product. Enter a competitor's name."
      4. Already selected fold: "`<name>` is already selected."
      5. Count of 15 or more: "You can track at most 15 competitors. Remove one to add another."

      It returns `null` when valid.
  - **Change `Onboarding.tsx`.**
    - Replace `competitorKey` and every local competitor-name comparison, including names in `sameCompetitor`, with `foldName` and `tidyName` from the module. `addTypedCompetitor` uses `competitorNameError`.
    - Keep the layout:
      - The Suggested group keeps its earlier condition.
      - The `empty` notice shows only its title. The `failed` notice body is "You can still start your feed."
      - The Selected group renders in every status. Its empty text depends on `suggestions.length > 0`: "Nothing selected yet. Tap a suggestion or type a name to add it." when true, "Nothing selected yet. Type a name to add it." when false.
      - The `onboarding-add` row with `TextField` "Add a competitor" and `Button` "Add" (`type="button"`) sits under Selected in every status.
    - Keep the add behavior:
      - Success either selects a matching visible suggestion with its link or appends `{ name, url: "", typed: true }`.
      - Both paths call `markEdited()`, then clear the input and error, keep focus in the field and announce "`<name>` added."
      - An error sets `competitorError`, announces it, keeps the text and focuses the field.
      - Enter without `isComposing` calls `preventDefault()` and adds.
      - `onChange` clears the error.
      - `unselectCompetitor` returns only non-typed items to the suggestions.
      - `selectCompetitor` refuses a tap once 15 are selected, using the limit error.
      - The new-draft reset clears the input and error.
    - Add the product-name conflict guard:
      - Derive `productConflict`: the first selected chip whose `foldName` equals `foldName(profile.product)`.
      - While it exists, render "`<name>` matches your product's name. Remove it to save." under the Selected chips. Use the field-error style, `role="alert"` and an id.
      - In `submitProfile`, when a conflict exists: send no request, announce the conflict text and focus that chip's remove button. Give each remove button a stable `data-remove` attribute.
    - `submitProfile` otherwise sends every chip as `{ text: name, source: "founder" }`.
  - Do not modify `app/test_onboarding.py`.
- **Files:**
  - `app/src/competitor-names.ts`
  - `app/src/screens/Onboarding.tsx`
  - `app/src/app.css`
  - `app/test_onboarding_add_competitor.py`
  - `app/test_competitor_names.py`
- **Depends:** none
- **Criteria:** 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16
- **Tests:**
  - **`app/test_competitor_names.py` (new, no build or browser)**
    - It runs `node` as a subprocess. The node script imports `app/src/competitor-names.ts` and prints `foldName` for every code point except the surrogates.
    - It asserts that every group of code points with equal `chr(c).casefold()` has a single `foldName` value.
    - It asserts `foldName("STRAẞE") == foldName("strasse")`.
    - It asserts that `nameLength` of 79 ASCII characters plus "😀" is 80.
    - It asserts that, for every code point, `tidyName` treats it as whitespace exactly when `str.isspace()` is true.
    - It skips with a message when `node` is older than 22.18.
  - **`app/test_onboarding_add_competitor.py` (Playwright)**
    - The docstring gives the invocation `python -B -m unittest discover -s app -p "test_onboarding*.py"` after `npm --prefix app run build`. The file imports only `draft_payload`, `READY_DRAFT`, `COMPETITORS` and `StaticApp`.
    - Cover the existing cases:
      - With `found`, `empty`, `failed` and `not_run` drafts, the field and `Add` are visible and "later in Product" is absent.
      - In `not_run` with no suggestions, the empty-selected text is exact.
      - Enter or `Add` adds a chip without a link and sends no save request.
      - A removed typed chip does not return to the suggestions.
      - " f5bot " selects the linked suggestion.
      - Spaces only, 81 characters and a product name in other letter case are rejected. A rejection keeps the text, shows the error and sets `aria-invalid`.
      - The limit of 15 is enforced for typing and tapping, and removing one re-enables adding.
      - The `PUT` payload holds the names with `source: "founder"`.
      - Saving with no competitors from `empty` reaches `/feed`.
      - A keyboard-only add works, with the error linked through `aria-describedby`.
    - Add these cases:
      - 79 ASCII characters plus one emoji is accepted.
      - Product `STRASSE` rejects `Straße`.
      - `STRAẞE` then `strasse` is rejected as a duplicate.
      - Regression: type `Syften`, go Back and rename the product to `syften`, then Next. The conflict message shows, Save sends no `PUT` and the chip's remove button is focused. After removal, Save sends a `PUT` without it and reaches `/feed`.

### signals-typed-competitors
- **Goal:** Prove that competitors typed during onboarding feed Brand Signals with no further edit. Use a running local discover server, as `discover/test_signals_owner.py` does, with a stub search and no network. Confirm a profile through `PUT /api/discover/profile` with founder-sourced competitors in mixed letter case, for example "syften" and "RedShip". Then `GET /api/discover/signals` returns exactly those names, in order, as `competitors`. No server code changes.
- **Files:** `discover/test_onboarding_typed_competitors.py`
- **Depends:** none
- **Criteria:** 14
- **Tests:** One test: save a confirmed profile through `PUT` with typed founder names, and check that Brand Signals lists them unchanged and in order.
