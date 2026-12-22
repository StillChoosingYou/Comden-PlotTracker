from functools import wraps

import psycopg
from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import db

bp = Blueprint("auth", __name__)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("auth.login"))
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


def sign_in(user_id):
    session.clear()
    session["user_id"] = user_id


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or "@" not in email or len(password) < 8:
            flash("Enter a name, a valid email and a password of 8+ characters.")
        else:
            try:
                user = db.one(
                    "INSERT INTO users (full_name, email, password_hash)"
                    " VALUES (%s, %s, %s) RETURNING user_id",
                    (name, email, generate_password_hash(password)),
                )
            except psycopg.errors.UniqueViolation:
                flash("That email is already registered.")
            else:
                sign_in(user["user_id"])
                return redirect(url_for("plots.board"))
    return render_template("auth.html", register=True)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = db.one(
            "SELECT * FROM users WHERE email = %s",
            (request.form.get("email", "").strip().lower(),),
        )
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            sign_in(user["user_id"])
            return redirect(url_for("plots.board"))
        flash("Wrong email or password.")
    return render_template("auth.html", register=False)


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("plots.board"))
