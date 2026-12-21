-- Email-first signup enrollment state, per-connection start limits and shared email send ledger.
-- Additive only: existing accounts, sessions, signup_sessions, email_codes and signup_slots are unchanged.
CREATE TABLE IF NOT EXISTS signup_enrollments (
    enrollment_id TEXT PRIMARY KEY,
    cookie_hash TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('new', 'existing')),
    stage TEXT NOT NULL CHECK (stage IN ('code', 'password', 'consumed', 'revoked')),
    code_hash TEXT,
    code_expires DOUBLE PRECISION,
    attempts INTEGER NOT NULL DEFAULT 0,
    resend_at DOUBLE PRECISION NOT NULL,
    verified_at DOUBLE PRECISION,
    password_expires DOUBLE PRECISION,
    ref TEXT,
    utm_source TEXT,
    utm_medium TEXT,
    utm_campaign TEXT,
    utm_term TEXT,
    utm_content TEXT,
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL,
    expires_at DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS signup_enrollments_email_idx ON signup_enrollments (email);
CREATE INDEX IF NOT EXISTS signup_enrollments_expires_at_idx ON signup_enrollments (expires_at);

CREATE TABLE IF NOT EXISTS signup_start_slots (
    id BIGSERIAL PRIMARY KEY,
    client TEXT NOT NULL,
    at DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS signup_start_slots_client_at ON signup_start_slots (client, at);

CREATE TABLE IF NOT EXISTS signup_email_sends (
    id BIGSERIAL PRIMARY KEY,
    email TEXT NOT NULL,
    at DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS signup_email_sends_email_at ON signup_email_sends (email, at);
