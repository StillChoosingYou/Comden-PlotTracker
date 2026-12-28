import os
import secrets
from datetime import datetime, timedelta, timezone

import click
import psycopg
from flask import Flask, abort, flash, g, render_template, request, session
from werkzeug.security import generate_password_hash

from . import admin_gate, db
from .live import SessionInterface, live_version
from .quotes import quote_of_the_day
from .web import password_stamp

MANILA = timezone(timedelta(hours=8))


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        DATABASE_URL=os.environ.get("DATABASE_URL"),
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=bool(os.environ.get("VERCEL")),
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        MAX_CONTENT_LENGTH=256 * 1024,
    )
    app.config.update(config or {})
    if not app.config["SECRET_KEY"] or not app.config["DATABASE_URL"]:
        raise RuntimeError("Set SECRET_KEY and DATABASE_URL")

    app.session_interface = SessionInterface()
    app.teardown_appcontext(db.close_db)

    from .auth import bp as auth_bp
    from .client import bp as client_bp
    from .live import bp as live_bp
    from .plots import bp as plots_bp
    from .tools import bp as tools_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(plots_bp)
    app.register_blueprint(tools_bp)
    app.register_blueprint(client_bp)
    app.register_blueprint(live_bp)
    app.register_blueprint(admin_gate.bp)

    @app.before_request
    def load_user_and_check_csrf():
        g.user = None
        if request.endpoint in ("static", "health"):
            return
        uid = session.get("user_id")
        g.user = db.one("SELECT * FROM users WHERE user_id = %s", (uid,)) if uid else None
        if g.user and session.get("pw") != password_stamp(g.user["password_hash"]):
            session.clear()
            g.user = None
        if g.user and g.user["role"] == "admin" and not admin_gate.device_ok(g.user):
            token = session.get("csrf_token")  # keep it, so this device's login form still works
            session.clear()
            if token:
                session["csrf_token"] = token
            g.user = None
            flash("Signed out: the admin panel is only open on one device. Log in again to move it here.", "warning")
        if request.endpoint == "live.version":
            return
        g.nav_badges = {"admin_pending": 0, "admin_tickets": 0, "reminders": 0}
        if g.user:
            now = datetime.now(MANILA).date()
            soon = now + timedelta(days=7)
            if g.user["role"] == "admin":
                row = db.one(
                    """
                    SELECT
                      (SELECT count(*) FROM assignment WHERE status = 'pending') AS pending_req,
                      (SELECT count(*) FROM ticket WHERE status IN ('open', 'in_progress')) AS open_tix
                    """
                )
                if row:
                    g.nav_badges["admin_pending"] = row["pending_req"]
                    g.nav_badges["admin_tickets"] = row["open_tix"]
            rem = db.one(
                """
                SELECT
                  (SELECT count(*) FROM reminder
                    WHERE user_id = %(me)s AND NOT is_done AND due_date <= %(soon)s)
                  + (SELECT count(*) FROM planting_log l
                      JOIN assignment a USING (assignment_id)
                      WHERE a.user_id = %(me)s AND l.status = 'growing'
                        AND l.harvest_due IS NOT NULL AND l.harvest_due <= %(soon)s)
                  AS cnt
                """,
                {"me": g.user["user_id"], "soon": soon},
            )
            if rem:
                g.nav_badges["reminders"] = rem["cnt"]

        if request.method == "POST":
            sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
            expected = session.get("csrf_token", "")
            if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
                abort(400, "Invalid form token. Reload the page and try again.")

    def csrf_token():
        return session.setdefault("csrf_token", secrets.token_hex(16))

    app.jinja_env.globals["csrf_token"] = csrf_token
    app.jinja_env.globals["live_version"] = live_version
    app.jinja_env.globals["manila_today"] = lambda: datetime.now(MANILA).date()
    app.jinja_env.globals["daily_quote"] = lambda: quote_of_the_day(datetime.now(MANILA).date())

    @app.template_filter("manila_dt")
    def manila_dt(value):
        if not value:
            return ""
        if value.tzinfo is None:
            return value.strftime("%Y-%m-%d %H:%M")
        return value.astimezone(MANILA).strftime("%b %d, %Y · %I:%M %p")

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        return response

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    def error_page(error):
        return render_template("error.html", error=error), error.code

    @app.get("/health")
    def health():
        db.one("SELECT 1")
        return {"status": "ok"}

    def plain_error(code, title, message):
        # Standalone page: must render even when the database is unreachable.
        return render_template("fallback.html", title=title, message=message), code

    @app.errorhandler(psycopg.OperationalError)
    def database_down(error):
        app.logger.error("Database unavailable: %s", type(error).__name__)
        return plain_error(503, "Service temporarily unavailable",
                           "We cannot reach the garden records right now. Please try again shortly.")

    @app.errorhandler(psycopg.DataError)
    def bad_data(_error):
        return plain_error(400, "That value was not accepted",
                           "Go back, check the numbers and text you entered, and try again.")

    @app.errorhandler(500)
    def server_error(_error):
        return plain_error(500, "Something went wrong",
                           "Your last action may not have been saved. Please check and try again.")

    @app.cli.command("init-db")
    def init_db():
        """Create and migrate database tables."""
        db.migrate()
        click.echo("Database ready.")

    @app.cli.command("create-admin")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.password_option()
    def create_admin(name, email, password):
        """Create an admin, or promote an existing account and reset its password."""
        if len(password) < 8:
            raise click.BadParameter("Password needs at least 8 characters.")
        db.get_db().execute(
            "INSERT INTO users (full_name, email, password_hash, role)"
            " VALUES (%s, %s, %s, 'admin')"
            " ON CONFLICT (email) DO UPDATE SET role = 'admin',"
            " password_hash = EXCLUDED.password_hash,"
            " admin_pin_hash = NULL, admin_device_hash = NULL",
            (name.strip(), email.strip().lower(), generate_password_hash(password)),
        )
        click.echo("Admin saved.")

    return app
