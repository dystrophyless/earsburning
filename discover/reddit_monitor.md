# Server Reddit monitor

Requires discover.reddit_fetch (#119), discover.reddit_html and discover.reddit
(#114) in the same Python 3.11+ installation. Use a server with permitted
Reddit HTML access and a persistent local SQLite volume shared with Discover.
Run as an unprivileged service user. Keep the database private.

Use the existing Discover account and product keys. Enabling a product permits
sending its saved search phrases to Reddit. Repeat --subreddit to include up
to five user-selected communities. No fixed community list is required.

    python -m discover.reddit_monitor enable --db /data/discover.sqlite3 --account owner --product crm
    python -m discover.reddit_monitor run --db /data/discover.sqlite3

Use the second command as the foreground command of one supervised server
process with restart on failure. Stop via the supervisor. A sibling .worker
SQLite file holds an exclusive writer lock for the lifetime of the worker.
Use once to run a single due cycle. A restart respects the saved next due time.

    python -m discover.reddit_monitor status --db /data/discover.sqlite3
    python -m discover.reddit_monitor show --db /data/discover.sqlite3 --account owner --product crm
    python -m discover.reddit_monitor disable --db /data/discover.sqlite3 --account owner --product crm

Status timestamps are Unix seconds. Idle workers check for opt-ins once a minute.
Active workers wait 15 minutes after completion or one hour after HTTP 429.
Each cycle rotates through up to eight unique search phrases, ranks communities
by matching post count per product and includes up to three recent communities
from prior matches. It checks up to ten distinct community feeds and ten
matching threads. These are initial HTML pages only. Shared public posts are
matched against each opted-in product by literal title or excerpt matches.
Only the latest observed comment tree is retained. Missing or unreadable pages
cannot prove a deletion. Partial indicates incomplete parsing or an empty page.
An HTTP failure aborts the batch and keeps prior results.

Results are stored separately from Discover feed snapshots. Read through show
or results(db, account, product) using a trusted server-side account identity.
Changing search terms suspends collection for that product until re-enabled.
Disabling removes its matches. Successful cycles expire unseen records after
seven days. Stop the supervisor before retiring the database.
