CREATE TABLE IF NOT EXISTS signup_slots (
    id BIGSERIAL PRIMARY KEY,
    client TEXT NOT NULL,
    at DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS signup_slots_client_at ON signup_slots (client, at);

-- Existing and sign-in sessions have no signup account.
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS signup_account TEXT;
