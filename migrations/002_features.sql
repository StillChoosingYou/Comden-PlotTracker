-- Feature expansion migration (idempotent)

ALTER TABLE plot ADD COLUMN IF NOT EXISTS zone text NOT NULL DEFAULT 'Zone A';
ALTER TABLE plot ADD COLUMN IF NOT EXISTS row_pos int;
ALTER TABLE plot ADD COLUMN IF NOT EXISTS col_pos int;
ALTER TABLE plot ADD COLUMN IF NOT EXISTS soil_type text NOT NULL DEFAULT '';
ALTER TABLE plot ADD COLUMN IF NOT EXISTS water_access boolean NOT NULL DEFAULT true;
ALTER TABLE plot ADD COLUMN IF NOT EXISTS notes text NOT NULL DEFAULT '';

ALTER TABLE planting_log ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'growing'
  CHECK (status IN ('growing', 'harvested', 'failed'));
ALTER TABLE planting_log ADD COLUMN IF NOT EXISTS harvested_on date;
ALTER TABLE planting_log ADD COLUMN IF NOT EXISTS yield_kg numeric(7,2)
  CHECK (yield_kg IS NULL OR yield_kg >= 0);

CREATE TABLE IF NOT EXISTS waitlist (
  waitlist_id     serial PRIMARY KEY,
  user_id         int NOT NULL REFERENCES users,
  plot_id         int NOT NULL REFERENCES plot,
  preferred_start date,
  notes           text NOT NULL DEFAULT '',
  status          text NOT NULL DEFAULT 'waiting'
                  CHECK (status IN ('waiting', 'notified', 'fulfilled', 'cancelled')),
  created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ticket (
  ticket_id   serial PRIMARY KEY,
  plot_id     int REFERENCES plot,
  reporter_id int NOT NULL REFERENCES users,
  category    text NOT NULL
              CHECK (category IN ('dispute', 'maintenance', 'pest', 'water', 'other')),
  priority    text NOT NULL DEFAULT 'normal'
              CHECK (priority IN ('low', 'normal', 'high')),
  subject     text NOT NULL,
  description text NOT NULL DEFAULT '',
  status      text NOT NULL DEFAULT 'open'
              CHECK (status IN ('open', 'in_progress', 'resolved', 'closed')),
  resolution  text NOT NULL DEFAULT '',
  created_at  timestamptz NOT NULL DEFAULT now(),
  resolved_at timestamptz
);

CREATE TABLE IF NOT EXISTS reminder (
  reminder_id serial PRIMARY KEY,
  user_id     int NOT NULL REFERENCES users,
  plot_id     int REFERENCES plot,
  title       text NOT NULL,
  due_date    date NOT NULL,
  kind        text NOT NULL DEFAULT 'task'
              CHECK (kind IN ('task', 'watering', 'harvest', 'renewal', 'inspection')),
  is_done     boolean NOT NULL DEFAULT false,
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_assignment_plot_status ON assignment (plot_id, status);
CREATE INDEX IF NOT EXISTS idx_assignment_user ON assignment (user_id);
CREATE INDEX IF NOT EXISTS idx_planting_log_assignment ON planting_log (assignment_id);
CREATE INDEX IF NOT EXISTS idx_waitlist_plot_status ON waitlist (plot_id, status);
CREATE INDEX IF NOT EXISTS idx_ticket_status ON ticket (status);
CREATE INDEX IF NOT EXISTS idx_reminder_user_due ON reminder (user_id, is_done, due_date);
CREATE INDEX IF NOT EXISTS idx_audit_log_changed ON audit_log (changed_at DESC);

ALTER TABLE waitlist ENABLE ROW LEVEL SECURITY;
ALTER TABLE ticket   ENABLE ROW LEVEL SECURITY;
ALTER TABLE reminder ENABLE ROW LEVEL SECURITY;
