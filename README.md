# Comden-PlotTracker

Records who uses which community garden plot and what they planted.

## Features (v0.2)

- **Status Board**: Live KPI summary, search, status/sun/zone filters, sorting, Grid/Table toggle, dark mode (signed-in users, protects gardener privacy)
- **Interactive Garden Map** (`/map`): 2D spatial layout with admin drag-and-drop grid editor and printable view
- **QR Code Tags** (`/plots/<id>/qr`, `/plots/qr-sheet`): Zero-dependency pure-Python SVG QR labels and printable multi-plot sheets
- **Waitlist System** (`/waitlist`): Queue position tracking per plot, notify/fulfill/cancel controls, and release alerts
- **Dispute & Maintenance Tickets** (`/tickets`): Categorized issue reporting with priorities, status workflow, and resolution notes
- **Reminders & Harvest Alerts** (`/reminders`): Custom reminders plus auto-surfaced harvest countdowns and expiring assignment alerts
- **Crop Rotation Advisor** (`/crops` & plot sidebar): 4-season rotation cycle guide, repeat-family warnings, companion/avoid lookup, harvest date estimator
- **Planting & Harvest Logs**: Status tracking (`growing` / `harvested` / `failed`), yield (kg), visual progress bars
- **Admin Command Center, Audit Log & Reports** (`/admin`, `/admin/audit`, `/admin/users`, `/reports`): Unified approvals queue, searchable audit trail, user role manager, SVG/CSS analytics, and formula-safe CSV exports
- **Bulk & Sample Plot Tools**: Single plot form, batch generator, and one-click 12-plot sample garden seed
- **Overlap Protection**: PostgreSQL GiST exclusion constraint blocks overlapping approved assignments

## Run locally (Windows PowerShell)

Needs Python 3.11+ and a PostgreSQL database (Supabase works).

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
$env:DATABASE_URL = "postgresql://..."
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
flask --app api.index init-db
flask --app api.index create-admin
flask --app api.index run --debug
```

Re-running `flask --app api.index init-db` safely applies `migrations/002_features.sql` using idempotent `IF NOT EXISTS` statements.

The app does not read `.env` files by itself. `.env.example` lists the variables.

## Deploy to Vercel

1. Run `init-db` (to apply all migrations) and `create-admin` once against your Supabase database.
2. Import the repository in Vercel.
3. Add `DATABASE_URL` (Supabase transaction pooler string) and `SECRET_KEY`.
4. Deploy.

## Tests

Use a throwaway database, because the tests **delete its tables**.

```powershell
$env:TEST_DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/plottracker_test"
python -m pytest
```

## Configuration management

- Branches: `main` (production), `develop`, `feature/*`, `hotfix/*`
- Commits: conventional format, such as `feat: add waitlist`
- Releases: semantic version tags
- Changes go through a pull request, and CI must pass before merge
- Secrets stay in environment variables, never in Git

## Known limits

No login rate limiting, email verification or password reset.

## Admin device lock

Each admin account works on one trusted browser. Another browser needs the password, a 6-digit PIN and a CAPTCHA, and signs the previous one out.
Run `migrations/004_admin_device.sql` (or `flask --app api.index init-db`) before deploying.
Forgot the PIN: `UPDATE users SET admin_pin_hash = NULL, admin_device_hash = NULL WHERE email = 'you@example.com';`
