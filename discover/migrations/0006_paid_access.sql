CREATE TABLE IF NOT EXISTS billing_access (
    account TEXT PRIMARY KEY,
    status TEXT, plan TEXT, subscription_id TEXT, trial_end TEXT, period_end TEXT,
    cancel_at_period_end INTEGER NOT NULL DEFAULT 0, access_until TEXT,
    had_trial INTEGER NOT NULL DEFAULT 0, amount INTEGER, currency TEXT, synced TEXT,
    ended_kind TEXT, ended_at TEXT,
    checkout_state TEXT NOT NULL DEFAULT 'none', checkout_token TEXT, checkout_key TEXT,
    checkout_plan TEXT, checkout_trial INTEGER, checkout_body TEXT,
    checkout_ambiguous INTEGER NOT NULL DEFAULT 0, checkout_inflight_until TEXT,
    checkout_started TEXT, checkout_id TEXT, checkout_url TEXT, checkout_expires TEXT,
    return_confirming_until TEXT
);

CREATE TABLE IF NOT EXISTS free_checks (
    id BIGSERIAL PRIMARY KEY, account TEXT NOT NULL, seq INTEGER NOT NULL CHECK (seq IN (1, 2)),
    product TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL, error TEXT,
    started TEXT NOT NULL, finished TEXT, window_start TEXT, window_end TEXT,
    sources TEXT, terms TEXT, items TEXT, qualifying INTEGER, unscored INTEGER,
    outcome TEXT, drafts_used INTEGER NOT NULL DEFAULT 0, cost TEXT, UNIQUE (account, seq)
);

CREATE TABLE IF NOT EXISTS free_check_drafts (
    account TEXT NOT NULL, check_id BIGINT NOT NULL, item TEXT NOT NULL, post TEXT NOT NULL,
    text TEXT NOT NULL, kind TEXT NOT NULL, updated TEXT NOT NULL, PRIMARY KEY (account, check_id, item)
);

CREATE TABLE IF NOT EXISTS trial_reminders (
    subscription_id TEXT NOT NULL, trial_end TEXT NOT NULL, account TEXT NOT NULL,
    state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, first_attempt_at TEXT,
    lease_until TEXT, sent_at TEXT, email_id TEXT, key_suffix INTEGER NOT NULL DEFAULT 0,
    error TEXT, PRIMARY KEY (subscription_id, trial_end)
);
