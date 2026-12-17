UI: none
**Data model (`discover/feed.py`).** `Store.__init__` also creates the table `decisions(seq INTEGER PRIMARY KEY AUTOINCREMENT, product TEXT NOT NULL, item TEXT NOT NULL, decision TEXT NOT NULL CHECK(decision IN ('pass','watch','ready')), saved TEXT NOT NULL)` plus an index on `(product, item, seq)`. Decisions live outside the `items` JSON snapshot, keyed by product and item id such as `hn:123`. A refresh rewrites only `feeds.items`, so decisions persist and reappear when an item returns. Reconfiguring the terms also leaves decisions intact.

**Shared store contract**, used by both tasks:
- `DECISIONS = ("pass", "watch", "ready")`
- `Store.feed(product)` keeps its existing shape. Each item gains `decision` (str or None) and `decided` (ISO str or None) from the highest-`seq` row for `(product, item id)`.
- `Store.decide(product, item, decision) -> dict` checks in this order:
  1. If `decision` is not a str in `DECISIONS`, raise `ValueError`.
  2. If the product is not configured, raise `KeyError`.
  3. If `item` is not an `id` in the product's current stored `items`, raise `KeyError`. Stale snapshots count; pending or empty feeds have no items.
  4. If the latest stored decision equals `decision`, insert nothing.
  5. Otherwise insert one row with `now()`.
  6. Return the item dict exactly as `feed()` would show it.
  Steps 2 to 5 run in one connection inside `BEGIN IMMEDIATE`. No write happens on any error.
- `Store.history(product, item) -> list[dict]` returns `[{"decision": str, "saved": str}, ...]` ordered by `seq`, or `[]` when there is none. It also works for items no longer in the feed.

**HTTP (`discover/__main__.py`).** Add `do_POST` to the handler class. Leave `do_GET` untouched. The checks run in this order:
1. Use the same Host comparison as GET, otherwise 403.
2. The path must equal `/api/discover/decisions`, otherwise 404.
3. The Content-Type media type, ignoring parameters, must be `application/json`, otherwise 400.
4. `Content-Length` must be an int from 0 to 4096, otherwise 400. Read exactly that many bytes.
5. Parse with `json.loads`. A decode or Unicode error gives 400. The body must be a dict with str `item` and `decision`, otherwise 400.
6. Call `store.decide(product, item, decision)`. `ValueError` gives 400 and `KeyError` gives 404.
7. On success return 200 with the JSON item and the same headers as GET (Content-Type application/json, Cache-Control no-store, X-Content-Type-Options nosniff, Content-Length).

Update `discover/README.md`: document the endpoint, its body, the status codes, the `decision` and `decided` fields, and that history is kept. Replace the sentence saying the demo does not track decision history; replies remain untracked.

**Risks and edge cases.**
- Repeated decision: a no-op that keeps the original `decided` time.
- Item leaving the feed: its decision stays hidden until the item returns, and decide gets 404 meanwhile.
- Pending state after reconfiguration: every decide gets 404.
- Concurrent poll refresh: handled by the transaction.
- An old DB without the table: created on open.
- Merging into `feed()` adds a query per call. Use a single grouped query, not one per item.
- The existing `test_http` compares GET to `store.feed()` and still holds because both include the new fields. Validate the value before the lookups so an invalid value on an unknown item returns 400.

**Verification.** Run `python -B -m unittest discover.test_feed discover.test_decisions discover.test_decisions_http`. Also run `python -B -m unittest discover -s orchestrator -t .` to confirm nothing else changed.
