CREATE TABLE IF NOT EXISTS referral_codes (
    account TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS signup_attribution (
    account TEXT PRIMARY KEY, ref TEXT, utm_source TEXT, utm_medium TEXT,
    utm_campaign TEXT, utm_term TEXT, utm_content TEXT);
