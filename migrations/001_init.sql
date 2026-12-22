CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE IF NOT EXISTS users (
  user_id       serial PRIMARY KEY,
  full_name     text NOT NULL,
  email         text NOT NULL UNIQUE,
  password_hash text NOT NULL,
  role          text NOT NULL DEFAULT 'gardener' CHECK (role IN ('admin', 'gardener'))
);

CREATE TABLE IF NOT EXISTS plot (
  plot_id      serial PRIMARY KEY,
  code         text NOT NULL UNIQUE,
  size_sqm     numeric(7,2) NOT NULL CHECK (size_sqm > 0),
  sun_exposure text NOT NULL CHECK (sun_exposure IN ('full', 'partial', 'shade')),
  condition    text NOT NULL DEFAULT 'usable' CHECK (condition IN ('usable', 'maintenance'))
);

-- end_date is exclusive; NULL means open-ended
CREATE TABLE IF NOT EXISTS assignment (
  assignment_id serial PRIMARY KEY,
  user_id       int NOT NULL REFERENCES users,
  plot_id       int NOT NULL REFERENCES plot,
  start_date    date NOT NULL,
  end_date      date,
  status        text NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'approved', 'rejected', 'released')),
  approved_by   int REFERENCES users,
  CHECK (end_date IS NULL OR end_date > start_date),
  CONSTRAINT no_plot_overlap EXCLUDE USING gist (
    plot_id WITH =,
    daterange(start_date, end_date, '[)') WITH &&
  ) WHERE (status = 'approved')
);

CREATE TABLE IF NOT EXISTS planting_log (
  log_id        serial PRIMARY KEY,
  assignment_id int NOT NULL REFERENCES assignment,
  crop_name     text NOT NULL,
  crop_family   text NOT NULL DEFAULT '',
  planted_on    date NOT NULL,
  harvest_due   date CHECK (harvest_due IS NULL OR harvest_due >= planted_on),
  notes         text NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS audit_log (
  audit_id   serial PRIMARY KEY,
  actor_id   int REFERENCES users,
  table_name text NOT NULL,
  record_id  int NOT NULL,
  action     text NOT NULL,
  changed_at timestamptz NOT NULL DEFAULT now()
);

-- Supabase exposes public tables through its REST API. Row-level security with
-- no policies blocks that route; the app connects as the table owner.
ALTER TABLE users        ENABLE ROW LEVEL SECURITY;
ALTER TABLE plot         ENABLE ROW LEVEL SECURITY;
ALTER TABLE assignment   ENABLE ROW LEVEL SECURITY;
ALTER TABLE planting_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log    ENABLE ROW LEVEL SECURITY;
