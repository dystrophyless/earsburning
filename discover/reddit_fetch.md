# Reddit discussion retrieval

Run from the repository root with Python 3.11+ and the page parser from
[PR #114](https://github.com/dystrophyless/earsburning/pull/114) installed in discover.
Use only with permission to retrieve the public pages.

    python -m discover.reddit_fetch --search "scheduling tool" --subreddit SaaS --limit 5
    python -m discover.reddit_fetch --thread "https://www.reddit.com/r/SaaS/comments/POST_ID/slug/"

Replace the example with a canonical lowercase post ID and actual slug.
Repeat flags to combine inputs. The command writes JSON to stdout. Each entry
in discussions contains the current parsed post and its comments, including
parent links and depth. Explicit threads come first, then new posts and
search results in page order. Searches and subreddit feeds are additive.
The command retrieves up to 20 unique listing pages and 1-20 unique threads.
truncated reports whether the thread limit skipped candidates.
coverage is initial_html_only. No pagination or collapsed replies are fetched.
An empty comment list cannot prove there are no replies.

For feed-only use, pass Pages().listings to reddit.html_source in #114.
The default Discover source remains unchanged. No credentials, page cache,
database writes or background polling are used. Reuse one Pages instance per
sequential run. HTTP 429 stops the run. Redirects, unreadable listings
(including possible zero-result searches), and missing posts fail the batch.
Keep the last successful snapshot on failure. Run offline tests with

    python -B -m unittest discover.test_reddit_fetch
