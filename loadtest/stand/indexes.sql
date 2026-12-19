-- GET /api/discover and GET /api/discover/product: discover/feed.py Store.current
-- reads the product by account.
CREATE INDEX IF NOT EXISTS loadtest_setups_account_product
    ON public.setups (account) INCLUDE (product);

-- GET /api/discover and GET /api/discover/product: discover/feed.py Store.feed
-- groups the account's decisions by item to get the most recent sequence.
-- POST /api/discover/decisions: Store.decide reads the latest decision for the
-- account, product and item before deciding whether to append a row.
CREATE INDEX IF NOT EXISTS loadtest_decisions_latest
    ON public.decisions (account, product, item, seq DESC) INCLUDE (decision, saved, reason);

-- GET /api/discover/profile and GET /api/discover: discover/profile.py
-- ProfileStore._row reads the confirmed profile by account. The stand's
-- synthetic profiles have small fixed values suitable for a covering index.
CREATE INDEX IF NOT EXISTS loadtest_profiles_account_cover
    ON public.profiles (account) INCLUDE (product, url, description, version, confirmed);
