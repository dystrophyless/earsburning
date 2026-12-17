## Goal
A founder reviews the local Discover feed for one configured product (`python -m discover`). Today they cannot record what they decided about a discussion. Every refresh shows the same items with no decision, so they cannot tell handled threads from new ones. This covers the save half of PRD FR4. After this change the founder can save `pass`, `watch` or `ready` for an item in the current feed, through the store or through `POST /api/discover/decisions` on the local server. The feed then shows each item's latest decision and when it was saved. Decisions and their ordered history survive refreshes, items that leave and later return to the feed, and process restarts on the same SQLite file. Invalid requests change nothing.
## Acceptance criteria
- [ ] A founder can save a decision `pass`, `watch` or `ready` for one item in the current feed of a configured product, and the feed then returns that item with its latest decision and the time it was saved.
- [ ] A saved decision survives a refresh that returns the same item and reopening the store from the same SQLite file.
- [ ] Every change of decision is kept in the item's decision history in order; saving the same decision twice in a row adds one history entry.
- [ ] A decision for an unknown product, an item that is not in the current feed, or a value other than `pass`, `watch` or `ready` is rejected and stored data stays unchanged.
- [ ] The local server accepts `POST /api/discover/decisions` with a JSON body `{"item": "<item id>", "decision": "<value>"}` under the same host check as the GET endpoint, and returns 200 with the updated item, 400 for invalid input and 404 for an unknown item.
- [ ] Unit tests in new test files cover each criterion without network access, and the existing tests still pass.
- [ ] Saving `pass`, `watch`, `pass` for one item makes `Store.history` return exactly three entries in that order, oldest first, each with `decision` and a UTC ISO `saved` time.
- [ ] Saving the decision that is already the item's latest leaves its `decided` time and history unchanged and still returns the item.
- [ ] In the feed, an item without a decision has `decision` and `decided` set to null, and every previously existing feed and item field keeps its name and value.
- [ ] A decided item that a refresh drops is no longer returned and cannot be decided (rejected as not in the current feed), and when a later refresh returns it again the feed shows its earlier decision.
- [ ] A POST without a `Content-Type: application/json` header, without a valid `Content-Length`, with a body over 4096 bytes, malformed JSON, a non-object body, or a missing or non-string `item` or `decision` returns 400 and stores nothing.
- [ ] A POST with a wrong Host header returns 403, a POST to any other path returns 404, and neither stores anything; GET responses for all paths are unchanged.
## Out of scope
Re-evaluation and reopening on new observations (the rest of FR4), decision reasons, undo or delete, accounts and access control, UI, publishing replies, and returning history through HTTP.
## Constraints
- Product code and docs only under `discover/`. Standard library only. Python 3.11+.
- Tests run offline in the read-only verifier: injected fetch functions, temporary SQLite files and loopback servers on port 0. No network.
- New tests go only in new files. Existing tests, including `discover/test_feed.py`, may be run but never edited, and they must pass unchanged.
- Backward compatible. Existing SQLite files keep working (`CREATE TABLE IF NOT EXISTS`). The `feeds` table is unchanged. GET response fields are unchanged. The new item fields `decision` and `decided` are additive.
- Security: the server stays on loopback with the existing exact Host check. Writes require `Content-Type: application/json`, which forces a browser CORS preflight the server does not answer and so blocks cross-site form posts. Bodies are limited to 4096 bytes. Use only parameterized SQL. Error responses use `send_error` and never echo stored data.
- Concurrency: the poll thread and the threaded server share the file. The membership check and the insert run in one transaction (`BEGIN IMMEDIATE`) on a single connection.
- Time stamps use the existing `now()` (UTC ISO 8601). History order comes from an autoincrement sequence, not from time stamps.
