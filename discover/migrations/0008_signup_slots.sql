CREATE TABLE IF NOT EXISTS signup_slots (
    id BIGSERIAL PRIMARY KEY,
    client TEXT NOT NULL,
    at DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS signup_slots_client_at ON signup_slots (client, at);

-- Signup-session provenance lives apart from sessions so the previous release's
-- three-value session insert keeps working after a rollback.
CREATE TABLE IF NOT EXISTS signup_sessions (
    token_hash TEXT PRIMARY KEY,
    account TEXT NOT NULL,
    created DOUBLE PRECISION NOT NULL
);
