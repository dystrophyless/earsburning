# Discover search demo

Run from the repository root with Python 3.11+ and no extra packages.

    python -m discover scheduler "social media scheduling" "content calendar"

Open http://127.0.0.1:8767/api/discover. The local server refreshes on launch
and 15 minutes after each completed search. Stop with Ctrl+C. Restart with
`python -m discover scheduler` to reuse settings or pass replacement phrases.
For a single JSON snapshot use `python -m discover scheduler --once`.
Keep terms public. Queries go to the HN Algolia index.

## Feed contract

One process serves one product. The local SQLite file under .runs stores
per-product settings and the latest complete snapshot. This is a single-user
development service without account authentication. Keep it on loopback.

- `checked` records the last attempt and `last_success` the last complete
  refresh in UTC. A successful search replaces the snapshot, including when
  the result is empty. A failed phrase discards the whole partial batch.
- `state` is pending before search, ready or empty on success, unavailable
  on initial failure and stale with previous data after a later failure.
  In the UI show uncertainty for stale results and disable reply actions.
- Key each card by productId and id. Render title as plain text. Show the
  original URL, platform, community, posted time and matched_terms.
  Prioritize request candidates. Keep uncertain, closed and promotion separate.
  These English heuristics cannot verify buyer intent or the current status
  of a conversation. No generation, automatic posting or fit score is enabled.

The adapter searches up to eight phrases, takes the latest 50 Ask HN hits per
phrase and checks literal matches locally. It stores no post body. Older hits
can fall out of the window. The demo does not track replies or decision history.

## Verification

Run `python -B -m unittest discover.test_feed` for offline tests.
On 17 Dec 2026 at 12:22 UTC, `python -B -m discover smoke67 CRM "project management" --once`
returned 12 distinct threads. The classifier marked [one request candidate](https://news.ycombinator.com/item?id=50930585),
two promotions and nine uncertain results. This snapshot demonstrates retrieval.
It does not establish recurring demand or willingness to pay.
