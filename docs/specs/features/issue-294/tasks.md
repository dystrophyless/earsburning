### s3-add-competitor
- **Goal:** Build the approved screen `onboarding-s3-add-competitor` on onboarding S3, following `docs/specs/features/issue-294/plan.md`. Frontend only: no API, backend or design-system changes.
  - **Layout**
    - The Suggested group keeps its current condition: status is neither `empty` nor `failed`.
    - The `empty` notice keeps only its title, "No competitors found", and has no body.
    - The `failed` notice keeps its title, "Competitor search didn't finish", and its body becomes "You can still start your feed."
    - The Selected group renders in every status. When it is empty, its text depends on `suggestions.length > 0`, not on the status:
      - "Nothing selected yet. Tap a suggestion or type a name to add it." when there are suggestions.
      - "Nothing selected yet. Type a name to add it." when there are none.
    - Under Selected, in every status, add a row with the class `onboarding-add`. It holds a design-system `TextField` labeled `Add a competitor` and a design-system `Button` labeled `Add` (`type="button"`) beside it. Style the row in `app.css` as a flex row that wraps on narrow screens.
    - The header lead text stays unchanged.
  - **State and helpers**
    - Add the type `SelectedCompetitor = CompetitorSuggestion & { typed?: true }` and use it for `selectedCompetitors`. A typed chip is `{ name, url: "", typed: true }`.
    - Add the state `competitorInput` and `competitorError`, and a `competitorField` ref.
    - Add `COMPETITORS_MAX = 15`, with a comment that it mirrors `discover/signals.py`.
    - Add the helper `competitorKey(t) = tidy(t).toLowerCase()`.
  - **`addTypedCompetitor()`** runs from `Add` and from Enter, with `name = tidy(input)`. It checks these rules in order:
    1. Empty → "Enter a competitor name."
    2. More than 80 characters (`NAME_MAX`) → "Use at most 80 characters."
    3. Key equals the product name's key (`profile.product`) → "That's your product. Enter a competitor's name."
    4. Key equals an already selected chip's key → "`<name>` is already selected."
    5. 15 already selected → "You can track at most 15 competitors. Remove one to add another."

    On an error: set `competitorError`, call `announce(error)`, keep the text and focus the field.

    On success:
    - If a visible suggestion has the same key, select it with `selectCompetitor`, which keeps its link and calls `markEdited()`.
    - Otherwise append the typed chip and call `markEdited()`.
    - Then clear the input and the error, keep focus in the field and call `announce("<name> added.")`.
  - **Field events**
    - Enter in the field, when `!e.nativeEvent.isComposing`, calls `preventDefault()` and adds. It never submits the form.
    - `onChange` clears the error.
  - **Existing handlers**
    - `unselectCompetitor` returns an item to the suggestions only when it is not `typed`.
    - `selectCompetitor` refuses a tap once 15 are selected, with the same limit error and announcement.
    - The new-draft reset also clears the input and the error.
    - `submitProfile` still sends every selected chip as `{ text: name, source: "founder" }`. Text in the input that was never added is not saved.
  - Do not modify `app/test_onboarding.py`.
- **Files:** `app/src/screens/Onboarding.tsx`, `app/src/app.css`, `app/test_onboarding_add_competitor.py`
- **Depends:** none
- **Criteria:** 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16
- **Tests:** A new Playwright file.
  - **Setup**
    - Its docstring states the supported invocation: run `npm --prefix app run build`, then `python -B -m unittest discover -s app -p "test_onboarding*.py"`.
    - It imports only `draft_payload`, `READY_DRAFT`, `COMPETITORS` and `StaticApp` from `app/test_onboarding.py`, never its `TestCase`.
  - **Cases**
    - With `found`, `empty`, `failed` and `not_run` drafts, the field and `Add` are visible, and "later in Product" does not appear inside the competitors card.
    - In `not_run` with no suggestions, the empty-selected text is exactly "Nothing selected yet. Type a name to add it."
    - Enter adds a chip without a link, clears the input, stays on S3 and sends no save request. The same holds for the `Add` button.
    - A removed typed chip does not appear under Suggested.
    - " f5bot " selects the F5Bot suggestion with its link.
    - Each of these is rejected, with the text kept, an error under the field and `aria-invalid` set:
      - spaces only
      - 81 characters, with a message containing "80"
      - the product name in different case
      - a duplicate in different case
    - With 15 selected, a 16th is refused with a message containing "15". After removing one, adding works again.
    - The `PUT /api/discover/profile` payload holds the typed and tapped names with `source: "founder"`.
    - Saving with no competitors from `empty` reaches `/feed` with `[]`.
    - A keyboard-only add works (Tab, type, Enter), and the error is the field's `aria-describedby` target.

### signals-typed-competitors
- **Goal:** Prove that competitors typed during onboarding feed Brand Signals with no further edit. Use a running local discover server, as `discover/test_signals_owner.py` does, with a stub search and no network. Confirm a profile through `PUT /api/discover/profile` with founder-sourced competitors in mixed letter case, for example "syften" and "RedShip". Then `GET /api/discover/signals` must return exactly those names, in order, as `competitors`. No server code changes: this checks behavior that already exists.
- **Files:** `discover/test_onboarding_typed_competitors.py`
- **Depends:** none
- **Criteria:** 14
- **Tests:** One test. Save a confirmed profile through `PUT` whose competitors are typed founder names, then check that Brand Signals lists them unchanged and in order.
