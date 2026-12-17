# Official Threads and X searches

Supply secrets through the process environment. Never put tokens in the command,
database or repository. The default source remains Ask HN.

- Threads uses [Meta keyword search](https://www.postman.com/meta/threads/documentation/dht3nzz/threads-api)
  with a user token in THREADS_ACCESS_TOKEN and threads_basic and
  threads_keyword_search permissions. Renew expired tokens outside Discover.
- X uses [recent search](https://docs.x.com/x-api/posts/search-recent-posts)
  with X_BEARER_TOKEN for a developer app. Set spending limits in the
  [developer console](https://docs.x.com/x-api/getting-started/pricing)
  before enabling scheduled reads. API calls may incur charges.

    python -m discover crm "CRM software" --sources threads --once
    python -m discover crm "CRM software" --sources threads,x --once
    python -m discover crm "CRM software" --sources hn,threads,x

Without --once the process refreshes immediately and every 900 seconds after
each refresh until stopped. The loopback feed is served at
http://127.0.0.1:8767/api/discover. Pass --sources on each launch. One product
has one snapshot per account. Use a separate product name to compare sources.

Each cycle requests one recent page per unique phrase per selected social API
(up to eight phrases, 25 Threads results or 10 X posts per request). X excludes
reposts. Avoid double quotes and backslashes in X phrases. Only literal matches
in returned text are kept. The feed contains matching posts, not full comment
trees. No pagination or automatic replies. This is a rolling snapshot.

A rejected, rate-limited or malformed response stops that refresh. The previous
combined snapshot for unchanged terms remains stale until a successful cycle.
Check the feed state, including after --once. An unavailable feed has no
successful snapshot. Offline checks use python -B -m unittest discover.test_social.
