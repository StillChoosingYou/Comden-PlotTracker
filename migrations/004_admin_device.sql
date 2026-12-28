-- One trusted device per admin account (idempotent)
ALTER TABLE users ADD COLUMN IF NOT EXISTS admin_pin_hash text;
ALTER TABLE users ADD COLUMN IF NOT EXISTS admin_device_hash text;
