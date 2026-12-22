import os
import secrets

import click
from flask import Flask, abort, g, render_template, request, session
from werkzeug.security import generate_password_hash

from . import db


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        DATABASE_URL=os.environ.get("DATABASE_URL"),
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=bool(os.environ.get("VERCEL")),
    )
    app.config.update(config or {})
    if not app.config["SECRET_KEY"] or not app.config["DATABASE_URL"]:
        raise RuntimeError("Set SECRET_KEY and DATABASE_URL")

    app.teardown_appcontext(db.close_db)

    from .auth import bp as auth_bp
    from .plots import bp as plots_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(plots_bp)

    @app.before_request
    def load_user_and_check_csrf():
        if request.endpoint == "static":
            return
        uid = session.get("user_id")
        g.user = db.one("SELECT * FROM users WHERE user_id = %s", (uid,)) if uid else None
        if request.method == "POST":
            sent = request.form.get("csrf_token", "")
            expected = session.get("csrf_token", "")
            if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
                abort(400, "Invalid form token. Reload the page and try again.")

    def csrf_token():
        return session.setdefault("csrf_token", secrets.token_hex(16))

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    def error_page(error):
        return render_template("error.html", error=error), error.code

    @app.cli.command("init-db")
    def init_db():
        """Create the tables."""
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
            " password_hash = EXCLUDED.password_hash",
            (name.strip(), email.strip().lower(), generate_password_hash(password)),
        )
        click.echo("Admin saved.")

    return app
