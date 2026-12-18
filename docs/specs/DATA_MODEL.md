# Discover data model

This describes the managed PostgreSQL schema in [discover/migrations](../../discover/migrations). The local SQLite stores implement the development behavior. Production deploys use the PostgreSQL migrations and can set `EB_MANAGED_SCHEMA=1` to disable legacy runtime table creation.

| Migration | Table | Keys and content |
| --- | --- | --- |
| 0001 | `users` | Email primary key, unique internal account ID, password salt and hash, creation time. |
| 0001 | `sessions` | Token primary key, email and expiry. |
| 0001 | `login_failures` | Email and failure time for throttling. |
| 0001 | `email_codes` | Email primary key, code hash, expiry, attempts and last send time. |
| 0001 | `feeds` | Primary key `(account, product)`. Stores terms, cached items, collection state and check/success times. |
| 0001 | `setups` | Account primary key, points to the current product by name. |
| 0001 | `decisions` | Sequence primary key. Account, product, item, decision, saved time and optional reason. Index on `(account, product, item, seq)`. |
| 0001 | `product_facts` | Sequence primary key. Product key, fact kind, name, value, source and timestamps. Index on `(product, kind, name, seq)`. |
| 0001 | `profiles` | Account primary key. Product, URL, description, fact snapshot version and confirmation time. |
| 0001 | `post_scores` | Primary key `(account, product, id, basis, provider)`. Stores request/fit scores, matched terms and scoring time. |
| 0002 | `social_budget` | Primary key `(platform, day)`. Tracks usage and whether an alert was issued. |
| 0002 | `social_phrases` | Primary key `(platform, phrase)`. Shared scheduling timestamps and cached items. |
| 0002 | `source_status` | Source primary key, latest check/success times and error. |
| 0003 | `fit_matches` | Primary key `(account, product, post, post_digest, facts_digest, model, evaluator)`. Stores the summary for one input and evaluator version. |
| 0004 | `brand_competitors` | Account primary key and founder-edited competitor list. |
| Migration runner | `discover_schema_migrations` | Version primary key. Tracks successfully applied numbered migrations. |

Account scope is enforced in the application. These migrations declare primary keys, uniqueness and enum checks. Their account and email relationships are logical and have no foreign key or row-level security clauses. Shared source scheduling and budgets use platform or source keys. Structured values such as cached items and match summaries are serialized into text columns.

The decision write checks that the item belongs to the current account/product feed. It appends a row when the decision or reason changes. An identical retry returns the existing timestamp. The feed reads the row with the greatest sequence for each item. The decision values are `pass`, `watch`, `ready` and `replied`. Only `pass` accepts a reason.

Confirmed profile facts use a versioned product key derived from account and profile version. The profile row selects the active snapshot. Fit summaries include both the post and facts digests so changed inputs do not reuse an old evaluation.

## Migration and verification

Run managed migrations before serving traffic that depends on new tables. [The migration runner](../../discover/migrate.py) applies numbered migrations under the database write lock and records applied versions. [PostgreSQL tests](../../discover/test_postgres.py) and [migration coverage](../../discover/test_fit_cache_migration.py) use an isolated `EB_TEST_DATABASE_URL`. A staging backup/restore drill and deployment verification establish operational behavior separately from local unit tests.
