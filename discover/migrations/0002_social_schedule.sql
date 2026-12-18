-- Threads and X scheduled collection (#192): shared daily budget, round-robin queue and source status.
CREATE TABLE IF NOT EXISTS social_budget (
    platform TEXT NOT NULL, day TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0,
    alerted INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (platform, day)
);
CREATE TABLE IF NOT EXISTS social_phrases (
    platform TEXT NOT NULL, phrase TEXT NOT NULL, queried TEXT, fetched TEXT,
    items TEXT NOT NULL DEFAULT '[]', PRIMARY KEY (platform, phrase)
);
CREATE TABLE IF NOT EXISTS source_status (
    source TEXT PRIMARY KEY, checked TEXT, success TEXT, error TEXT
);
