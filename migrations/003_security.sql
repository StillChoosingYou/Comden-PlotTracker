-- Auth security & rate limiting migration (idempotent)

ALTER TABLE users ADD COLUMN IF NOT EXISTS last_login_at timestamptz;
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_updated_at timestamptz;

CREATE TABLE IF NOT EXISTS login_attempt (
  attempt_id   serial PRIMARY KEY,
  email        text NOT NULL,
  ip_address   text NOT NULL DEFAULT '',
  attempted_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_login_attempt_lookup
  ON login_attempt (email, ip_address, attempted_at DESC);

ALTER TABLE login_attempt ENABLE ROW LEVEL SECURITY;
