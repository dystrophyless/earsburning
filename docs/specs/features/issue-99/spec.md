## Goal
The Product & Growth Lead runs the local Discover service (`python -m discover`) to track Ask HN threads for a product and to record pass, watch or ready decisions. Right now every row in the SQLite store is global: `feeds` is keyed by product name only, and `decisions` has no owner. Any code that opens the same file can read or overwrite another person's products, items and decision history. This blocks the planned sign-in (#108). The expected outcome is that every product, item and decision is stored under exactly one account and every Store read and write is filtered by that account. The account comes only from trusted process configuration (one account per running server, default `owner`) and never from the request. Data that already exists is assigned to `owner`, and the owner's commands, JSON responses and status codes do not change. A second account sees the first account's IDs as not found, gets empty lists, and has every write rejected with nothing stored. Local repeatable tests show all of this.

## Acceptance criteria
- [ ] Every product, item and decision belongs to one account.
- [ ] The owner reads and writes as before.
- [ ] A second account gets not-found for the first account's IDs, an empty list and a rejected write.
- [ ] Cover both success and failure with repeatable local tests in new test files and document the results in the PR.
- [ ] Opening a database created before this change keeps every existing product, snapshot and decision, assigns them to account `owner`, and opening it again creates no duplicates.
- [ ] Two accounts can configure the same product name in one database file, and refreshing or deciding in one leaves the other's terms, items and history unchanged.
- [ ] `Store(path)` and `python -m discover <product>` with no account setting act as account `owner`; `--account <name>` or the `DISCOVER_ACCOUNT` environment variable selects a different account, and the flag wins if both are set.
- [ ] An account name that is empty or does not match `[a-z0-9][a-z0-9_-]{0,63}` is rejected with ValueError from Store, or an argparse error from the CLI, before anything is written.
- [ ] A server for a second account answers GET /api/discover for the owner's product with 404, and a POST decision for the owner's item with 404, and stores no decision row.
- [ ] An account named in the request body, the query string or any request header is ignored: the server still uses its configured account, and the owner's data is neither returned nor changed.
- [ ] All existing tests in discover/test_feed.py, discover/test_decisions.py and discover/test_decisions_http.py pass unchanged.

## Out of scope
Live posting, paid services, unrelated modules and changes to the #56 design system. Sign-in, sessions, tokens, and mapping requests to accounts (#108). Sharing between accounts, listing accounts, an HTTP endpoint for history or for product lists, UI, deployment and production data.

## Constraints
- Authentication boundary (owner decision on #99): ownership is enforced inside `discover.feed.Store`. The account is fixed per Store instance and per running process. It must never be derived from the request body, query or headers.
- Backward compatibility: keep all existing public signatures: `Store(path)`, `configure(product, terms)`, `feed(product)`, `decide(product, item, decision)`, `history(product, item)`, `refresh(product, fetch=search)`, `handler(store, product)` and `poll(store, product, stop, interval)`. `poll` must still call `store.refresh(product)` with exactly one argument. Keep the existing JSON response shapes, field names and status codes. Do not add an account field to responses.
- Cross-account access looks the same as a missing ID: KeyError from the Store, and 404 over HTTP. Never reveal whether another account owns an ID.
- Migration runs in Store construction inside one `BEGIN IMMEDIATE` transaction. It is idempotent and safe if two processes open the same file. If it fails, the old data stays readable.
- Standard library only. Python 3.11+. Parameterized SQL only. Stay on loopback. No network in tests: inject `fetch`.
- Tests use temporary SQLite files and labeled fixture accounts such as `fixture-owner` and `fixture-second`. Do not use real user data. Do not edit existing tests. New tests go only in new files.
- Follow the Issue → branch → PR workflow. Full-Stack & API Lead owns this. Reconcile with #96, #97 and #98 notes. No production deployment.

## Implementation plan
UI: none

Approach: scope the Store instance to one account, `Store(path, account="owner")`. Every SQL statement adds `account=?`. The existing positional API, `handler` and `poll` are untouched, so the owner path and the current tests keep working. A second account is another Store object on the same file. Items stay in the per-feed JSON snapshot, so each item belongs to the account of its feed row.

discover/feed.py:
- `ACCOUNT_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")`. `Store.__init__(self, path, account="owner")` raises ValueError("Invalid account") unless `ACCOUNT_RE.fullmatch` passes and the value is a str. It validates before connecting or writing, then sets `self.account`.
- Schema. New table `feeds(account TEXT NOT NULL, product TEXT NOT NULL, terms, state, checked, success, items, PRIMARY KEY(account, product))`. `decisions` gains `account TEXT NOT NULL DEFAULT 'owner'`. Replace the index with `decisions_item ON decisions(account, product, item, seq)`.
- Migration inside `BEGIN IMMEDIATE`:
  - Create the tables if they are missing.
  - If `PRAGMA table_info(feeds)` has no `account` column: create `feeds_new`, copy the rows with `'owner'`, drop `feeds` and rename `feeds_new`.
  - If `decisions` has no `account` column: `ALTER TABLE ADD COLUMN ... DEFAULT 'owner'`.
  - Drop and recreate the index.
  - Commit, or roll back on error.
- configure: `INSERT(account, product, terms) ... ON CONFLICT(account, product) DO UPDATE ... WHERE feeds.terms != excluded.terms`.
- feed, decide, history and refresh filter `feeds` and `decisions` by `account=?`. decide inserts `account`. The latest-decision subquery filters both account and product.
- New method `products()` returns the sorted product names for this account, or [] if there are none.

discover/__main__.py:
- Add `--account`, defaulting to `os.environ.get("DISCOVER_ACCOUNT") or "owner"`. Build `Store(args.db, account=args.account)`. Turn its ValueError into `parser.error`.
- In `do_GET`, catch KeyError from `store.feed` and send 404.
- Nothing in either handler reads an account from the request.

discover/README.md: document accounts, the default `owner`, the flag and env var, the migration, 404 for other accounts, and how to run the new tests.

Risks and edge cases:
- The migration races another process. BEGIN IMMEDIATE serializes them.
- An old-style DB with an empty `decisions` table.
- The same product name in two accounts.
- A stale snapshot from an earlier refresh.
- `refresh` for an unknown product still raises KeyError, so main keeps its first-run error.
- An exception in GET used to drop the connection. It now returns 404.
- The Mock-based poll test requires the single-argument refresh call. The account must therefore live on the Store and must not be passed through poll.

Verification:
- Run the new test files plus the unchanged existing suites: `python -B -m unittest discover.test_feed discover.test_decisions discover.test_decisions_http discover.test_accounts discover.test_accounts_http`.
- Run ruff on discover/.
- The PR lists the commands and their results.

```json tasks
[{"id":"account-store","goal":"In discover/feed.py, scope Store to one account. Store(path, account='owner'). Validate the account with re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}') before any DB access, otherwise raise ValueError('Invalid account'). Expose self.account. Schema: feeds(account TEXT NOT NULL, product TEXT NOT NULL, terms TEXT NOT NULL, state TEXT DEFAULT 'pending', checked TEXT, success TEXT, items TEXT DEFAULT '[]', PRIMARY KEY(account, product)). decisions gains account TEXT NOT NULL DEFAULT 'owner'. Index decisions_item on (account, product, item, seq). Migrate idempotently in __init__ inside one BEGIN IMMEDIATE transaction, rolling back on error: if feeds lacks an account column, copy its rows into a new table as 'owner', drop the old table and rename. If decisions lacks the column, ALTER ADD COLUMN with default 'owner'. Recreate the index. configure, feed, decide, history and refresh keep their exact signatures and return shapes, and every SELECT, INSERT and UPDATE filters or writes account=self.account. Another account's product or item raises KeyError, exactly like a missing one. history returns []. Add products() returning a sorted list of this account's product names. Use parameterized SQL only. Existing tests must pass unedited.","files":["discover/feed.py","discover/test_accounts.py"],"depends":[],"criteria":[1,2,3,4,5,6,7,8,11],"tests":["Build a legacy-schema DB file with one feed and two decisions. Open it with Store(path) twice, then check that the feed, items and history are intact under owner, with no duplicate rows.","With fixture-owner and fixture-second on one file: the second account gets KeyError from feed and decide for the owner's product and item, [] from history and products(), and the owner's history stays unchanged. Then both configure the same product name, and a refresh or decision in one leaves the other unchanged.","Store(path, account='') and Store(path, account='Bad Name') raise ValueError and create no tables."]},{"id":"account-http-cli","goal":"In discover/__main__.py, add an --account CLI option whose default is os.environ.get('DISCOVER_ACCOUNT') or 'owner'; the flag wins over the env var. Construct Store(args.db, account=args.account) and turn ValueError into parser.error. Keep the signatures handler(store, product) and poll(store, product, stop, interval) unchanged. poll must still call store.refresh(product) with one argument. In do_GET, catch KeyError from store.feed and send 404. POST already maps KeyError to 404. Never read an account from the body, the query or headers. Keep response shapes unchanged. Update discover/README.md with: the account model, default owner, --account and DISCOVER_ACCOUNT, migration of existing data to owner, 404 for other accounts' IDs, and the test commands. Depends on Store(path, account=...) raising KeyError for another account's product and item.","files":["discover/__main__.py","discover/README.md","discover/test_accounts_http.py"],"depends":["account-store"],"criteria":[2,3,4,7,8,9,10,11],"tests":["Set up a fixture-owner store with item hn:123 for product p, then start handler(Store(path, account='fixture-second'), 'p'). Check that GET /api/discover returns 404. POST {item: hn:123, decision: watch} with an X-Discover-Account: fixture-owner header and an account field in the body must return 404 and leave the owner's history empty. A server for the owner still returns 200 for both.","main() argument parsing: the default is owner. DISCOVER_ACCOUNT=fixture-second is used when there is no flag, --account overrides it, and an invalid name causes SystemExit before the DB is created (use patched sys.argv and environ with --once and an injected search)."]}]
```