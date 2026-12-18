CREATE TABLE IF NOT EXISTS users (
    email TEXT PRIMARY KEY, account TEXT NOT NULL UNIQUE,
    salt BYTEA NOT NULL, hash BYTEA NOT NULL, created DOUBLE PRECISION NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, email TEXT NOT NULL, expires DOUBLE PRECISION NOT NULL
);
CREATE TABLE IF NOT EXISTS login_failures (email TEXT NOT NULL, at DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS email_codes (
    email TEXT PRIMARY KEY, hash TEXT NOT NULL, expires DOUBLE PRECISION NOT NULL,
    attempts INTEGER NOT NULL, sent DOUBLE PRECISION NOT NULL
);
CREATE TABLE IF NOT EXISTS feeds (
    account TEXT NOT NULL, product TEXT NOT NULL, terms TEXT NOT NULL,
    state TEXT DEFAULT 'pending', checked TEXT, success TEXT, items TEXT DEFAULT '[]',
    PRIMARY KEY (account, product)
);
CREATE TABLE IF NOT EXISTS setups (account TEXT PRIMARY KEY, product TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS decisions (
    seq BIGSERIAL PRIMARY KEY, account TEXT NOT NULL DEFAULT 'owner',
    product TEXT NOT NULL, item TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('pass', 'watch', 'ready', 'replied')),
    saved TEXT NOT NULL, reason TEXT
);
CREATE INDEX IF NOT EXISTS decisions_item ON decisions (account, product, item, seq);
CREATE TABLE IF NOT EXISTS product_facts (
    seq BIGSERIAL PRIMARY KEY, product TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('audience', 'task', 'capability', 'limit', 'plan', 'competitor', 'phrase', 'community')),
    name TEXT NOT NULL, value TEXT NOT NULL, source TEXT NOT NULL, dated TEXT NOT NULL, saved TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS product_facts_lookup ON product_facts (product, kind, name, seq);
CREATE TABLE IF NOT EXISTS profiles (
    account TEXT PRIMARY KEY, product TEXT NOT NULL, url TEXT NOT NULL,
    description TEXT NOT NULL, version INTEGER NOT NULL, confirmed TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS post_scores (
    account TEXT, product TEXT, id TEXT, basis TEXT, provider TEXT,
    request DOUBLE PRECISION, fit DOUBLE PRECISION, matched TEXT, scored TEXT,
    PRIMARY KEY (account, product, id, basis, provider)
);
