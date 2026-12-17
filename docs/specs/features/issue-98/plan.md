UI: none
**Approach.** Add `discover/facts.py` with a `FactStore` class beside the existing `Store` (`discover/feed.py`). The two share only the SQLite file path. There is no HTTP surface: the service is single-user and loopback-only, and account isolation needs accounts that do not exist yet. The code follows `Store`'s patterns: one connection per call, closed with `contextlib.closing`, and `BEGIN IMMEDIATE` for writes. Writes are append-only history, like the `decisions` table.

**Schema.**
`CREATE TABLE IF NOT EXISTS product_facts (seq INTEGER PRIMARY KEY AUTOINCREMENT, product TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('audience','task','capability','limit')), name TEXT NOT NULL, value TEXT NOT NULL, source TEXT NOT NULL, dated TEXT NOT NULL, saved TEXT NOT NULL)`
Add an index on `(product, kind, name, seq)`. The current fact for each `(product, kind, name)` is the row with `MAX(seq)`. The table name does not collide with `feeds` or `decisions`.

**Interface.**
- `KINDS = ("audience","task","capability","limit")`
- `CAPABILITY_VALUES = ("supported","unsupported")`
- `FactStore(path)` creates the table.
- `save(product, facts) -> list[dict]`. `facts` is a non-empty list of dicts with string keys `kind`, `name`, `value`, `source`, `dated`. The whole batch is validated before any write:
  - `product` and `name`: non-empty strings after strip, at most 80 characters.
  - `kind`: one of `KINDS`.
  - `value`: a non-empty string of at most 500 characters. For a capability it must be in `CAPABILITY_VALUES`.
  - `source`: a non-empty string after strip, at most 500 characters.
  - `dated`: a string that fully matches `\d{4}-\d{2}-\d{2}`, parses with `date.fromisoformat`, and is not after `datetime.now(timezone.utc).date()`.
  - No duplicate `(kind, name)` in the batch.
  - Non-list input, an empty list, or non-dict items also raise `ValueError`.

  Rows are inserted in list order inside `BEGIN IMMEDIATE`, with rollback on any exception. Strings are stored verbatim. `save` returns `facts(product)`.
- `facts(product) -> list[dict]` returns current rows as `{kind, name, value, source, dated}`, ordered by ascending `seq`. An unknown product returns `[]`.
- `capability(product, name) -> dict` returns the current capability row in the same shape. If there is none, it returns `{"kind":"capability","name":name,"value":"unknown","source":None,"dated":None}`.
- `history(product, kind, name) -> list[dict]` returns all rows in `seq` order, including `saved` (UTC ISO timestamp).

**Docs.** Add a "Product facts" section to `discover/README.md`. It covers the kinds, the date and source rules, unknown semantics, atomic rejection, save-order reload and the test command `python -B -m unittest discover.test_facts`.

**Resolved prior findings.**
1. #96/#97: an explicit coordinator gate and field mapping are now in Constraints.
2. Ordering: reload now follows save order (`seq`), not a kind sort, and a shuffled-batch test is required.
3. Explicit tests are now required for:
   - an unknown capability on an empty product;
   - the capability value `maybe`;
   - an unknown kind;
   - a duplicate key in one batch;
   - an empty product or name.

**Risks and edge cases.**
- If the coordinator's #96 confirmation fails, PM must rename fields and replan.
- The future-date test must compute tomorrow from the UTC clock. Success fixtures use fixed past dates.
- On Windows, an open connection locks the temp file. Close every connection before cleanup.
- A whitespace-only source, date, name or product counts as missing.
- Saving a capability `unknown` is rejected, so `unknown` always means no evidence.
- A resave reorders that fact to the end. This is documented, and the resave test asserts it.

**Verification.**
- `python -B -m unittest discover.test_facts discover.test_feed discover.test_decisions discover.test_decisions_http`
- `ruff check --isolated discover`
- The PR lists the test counts and outcomes for criterion 5.
