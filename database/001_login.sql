ALTER TABLE app_users ADD COLUMN username text UNIQUE;
ALTER TABLE customers ADD COLUMN city text, ADD COLUMN client_code text;
CREATE TABLE login_sessions (
    token_digest bytea PRIMARY KEY,
    membership_id uuid NOT NULL REFERENCES company_memberships(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
