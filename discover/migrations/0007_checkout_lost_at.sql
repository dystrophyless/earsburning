-- A lost checkout create is recovered by listing the account's Polar sessions.
ALTER TABLE billing_access ADD COLUMN IF NOT EXISTS checkout_lost_at TEXT;
