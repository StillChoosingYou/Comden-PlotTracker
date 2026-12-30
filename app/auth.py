import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps

import psycopg
from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import admin_gate, db
from .web import password_stamp, safe_next

bp = Blueprint("auth", __name__)

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15

# Dummy hash so unknown emails take roughly the same verification time as real accounts.
_DUMMY_HASH = generate_password_hash("comden-timing-equalizer-placeholder")


def _client_ip():
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return (forwarded or request.remote_addr or "")[:64]


def _locked_until(email, ip):
    """Return remaining lockout minutes if rate-limited, else 0."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=LOCKOUT_MINUTES)
    try:
        row = db.one(
            """
            SELECT count(*) AS cnt, min(attempted_at) AS oldest
            FROM login_attempt
            WHERE email = %s AND ip_address = %s AND attempted_at >= %s
            """,
            (email, ip, cutoff),
        )
    except psycopg.errors.UndefinedTable:
        return 0
    if not row or row["cnt"] < MAX_FAILED_ATTEMPTS:
        return 0
    release_at = row["oldest"] + timedelta(minutes=LOCKOUT_MINUTES)
    remaining = (release_at - datetime.now(timezone.utc)).total_seconds()
    return max(1, int((remaining + 59) // 60)) if remaining > 0 else 0


def _failed_count(email, ip):
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=LOCKOUT_MINUTES)
    try:
        row = db.one(
            "SELECT count(*) AS cnt FROM login_attempt"
            " WHERE email = %s AND ip_address = %s AND attempted_at >= %s",
            (email, ip, cutoff),
        )
        return row["cnt"] if row else 0
    except psycopg.errors.UndefinedTable:
        return 0


def _record_failure(email, ip):
    try:
        db.get_db().execute(
            "INSERT INTO login_attempt (email, ip_address) VALUES (%s, %s)",
            (email, ip),
        )
        # Opportunistic cleanup of stale records
        cutoff = datetime.now(timezone.utc) - timedelta(days=1)
        db.get_db().execute("DELETE FROM login_attempt WHERE attempted_at < %s", (cutoff,))
    except psycopg.errors.UndefinedTable:
        pass


def _clear_failures(email, ip):
    try:
        db.get_db().execute(
            "DELETE FROM login_attempt WHERE email = %s AND ip_address = %s",
            (email, ip),
        )
    except psycopg.errors.UndefinedTable:
        pass


def _touch_last_login(user_id):
    try:
        db.get_db().execute(
            "UPDATE users SET last_login_at = now() WHERE user_id = %s",
            (user_id,),
        )
    except psycopg.errors.UndefinedColumn:
        pass


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if g.user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def home_for(role):
    return url_for("tools.admin_hub" if role == "admin" else "client.home")


def destination(role, next_url):
    """Where to go after signing in: the requested page, else the role's home."""
    wanted = "" if next_url == "/" else next_url
    return safe_next(wanted, home_for(role))


def client_only(view):
    """Actions that belong to gardeners. Admins manage plots and do not queue for them."""
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if g.user["role"] == "admin":
            flash("Admin accounts manage plots. Use a gardener account to request one.", "warning")
            return redirect(url_for("tools.admin_hub"))
        return view(*args, **kwargs)

    return wrapped


def sign_in(user_id, password_hash, remember=False):
    session.clear()
    session.permanent = bool(remember)
    session["user_id"] = user_id
    session["pw"] = password_stamp(password_hash)
    session["csrf_token"] = secrets.token_hex(16)
    session["tour"] = secrets.token_hex(4)  # tutorials show again after each login


@bp.route("/register", methods=["GET", "POST"])
def register():
    next_url = request.form.get("next") or request.args.get("next", "")
    if g.get("user") and request.method == "GET":
        return redirect(destination(g.user["role"], next_url))
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or "@" not in email or len(password) < 8:
            flash("Enter a name, a valid email and a password of 8+ characters.", "error")
        else:
            try:
                user = db.one(
                    "INSERT INTO users (full_name, email, password_hash)"
                    " VALUES (%s, %s, %s) RETURNING user_id, password_hash",
                    (name, email, generate_password_hash(password)),
                )
            except psycopg.errors.UniqueViolation:
                flash("That email is already registered.", "warning")
            else:
                db.audit(user["user_id"], "users", user["user_id"], "registered")
                _touch_last_login(user["user_id"])
                sign_in(user["user_id"], user["password_hash"])
                flash("Account created. Welcome to Community Garden Plot Tracker!", "success")
                return redirect(destination("gardener", next_url))
    return render_template("auth.html", register=True, next_url=next_url)


@bp.route("/login", methods=["GET", "POST"])
def login():
    next_url = request.form.get("next") or request.args.get("next", "")
    if g.get("user") and request.method == "GET":
        return redirect(destination(g.user["role"], next_url))
    auth_error = False
    locked_mins = 0
    prefill_email = ""

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        remember = request.form.get("remember") in ("1", "on", "true")
        ip = _client_ip()
        prefill_email = email

        locked_mins = _locked_until(email, ip)
        if locked_mins:
            auth_error = True
            flash(
                f"Too many failed attempts. Please wait {locked_mins} minute(s) before trying again.",
                "error",
            )
            return render_template(
                "auth.html",
                register=False,
                next_url=next_url,
                auth_error=True,
                locked_mins=locked_mins,
                prefill_email=prefill_email,
            )

        user = db.one("SELECT * FROM users WHERE email = %s", (email,))
        pw_hash = user["password_hash"] if user else _DUMMY_HASH
        valid = check_password_hash(pw_hash, password)

        if user and valid:
            _clear_failures(email, ip)
            if user["role"] == "admin":
                if "admin_device_hash" not in user:
                    flash("Admin sign-in needs a database update: run migrations/004_admin_device.sql.", "error")
                    return redirect(url_for("auth.login"))
                if not admin_gate.device_ok(user):
                    return admin_gate.begin(user, remember, next_url)
            _touch_last_login(user["user_id"])
            sign_in(user["user_id"], user["password_hash"], remember=remember)
            db.audit(user["user_id"], "users", user["user_id"], "login_success")
            flash(f"Signed in as {user['full_name']}.", "success")
            return redirect(destination(user["role"], next_url))

        auth_error = True
        _record_failure(email, ip)
        fails = _failed_count(email, ip)
        remaining = max(0, MAX_FAILED_ATTEMPTS - fails)
        if user:
            action = "login_locked" if remaining == 0 else "login_failed"
            db.audit(user["user_id"], "users", user["user_id"], action)
        if remaining == 0:
            locked_mins = LOCKOUT_MINUTES
            flash(
                f"Account sign-in temporarily locked for {LOCKOUT_MINUTES} minutes due to repeated failed attempts.",
                "error",
            )
        elif remaining <= 2:
            flash(
                f"Invalid email or password. {remaining} attempt(s) remaining before temporary lockout.",
                "error",
            )
        else:
            flash("Invalid email or password.", "error")

    return render_template(
        "auth.html",
        register=False,
        next_url=next_url,
        auth_error=auth_error,
        locked_mins=locked_mins,
        prefill_email=prefill_email,
    )


@bp.post("/logout")
def logout():
    uid = session.get("user_id")
    if uid:
        db.audit(uid, "users", uid, "logout")
    session.clear()
    flash("You have been securely signed out.", "info")
    return redirect(url_for("plots.board"))


@bp.route("/security", methods=["GET", "POST"])
@login_required
def security():
    if request.method == "POST":
        current_pw = request.form.get("current_password", "")
        new_pw = request.form.get("new_password", "")
        confirm_pw = request.form.get("confirm_password", "")
        if not check_password_hash(g.user["password_hash"], current_pw):
            flash("Current password is incorrect.", "error")
        elif len(new_pw) < 8:
            flash("New password must be at least 8 characters.", "warning")
        elif new_pw != confirm_pw:
            flash("New password and confirmation do not match.", "warning")
        elif check_password_hash(g.user["password_hash"], new_pw):
            flash("Choose a different password from your current one.", "warning")
        else:
            new_hash = generate_password_hash(new_pw)
            try:
                db.get_db().execute(
                    "UPDATE users SET password_hash = %s, password_updated_at = now() WHERE user_id = %s",
                    (new_hash, g.user["user_id"]),
                )
            except psycopg.errors.UndefinedColumn:
                db.get_db().execute(
                    "UPDATE users SET password_hash = %s WHERE user_id = %s",
                    (new_hash, g.user["user_id"]),
                )
            db.audit(g.user["user_id"], "users", g.user["user_id"], "password_changed")
            sign_in(g.user["user_id"], new_hash, remember=session.permanent)
            flash("Password updated and session refreshed.", "success")
            return redirect(url_for("auth.security"))

    activity = db.query(
        """
        SELECT action, changed_at
        FROM audit_log
        WHERE actor_id = %s AND table_name = 'users' AND record_id = %s
        ORDER BY changed_at DESC
        LIMIT 12
        """,
        (g.user["user_id"], g.user["user_id"]),
    )
    return render_template("security.html", activity=activity)
