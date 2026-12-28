"""One trusted device per admin account.

A correct password is enough on the trusted device. Any other browser must also
pass a PIN and a CAPTCHA; doing so moves the trust there and signs the old one out.
"""
import hashlib
import hmac
import random
import secrets
import time

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import db
from .web import password_stamp, safe_next

bp = Blueprint("admin_gate", __name__)

DEVICE_COOKIE = "admin_device"
DEVICE_DAYS = 365
PENDING_SECONDS = 300
CAPTCHA_LENGTH = 5

# Seven-segment strokes on a 20 x 36 cell.
_SEGMENTS = {
    "a": ((2, 2), (18, 2)), "b": ((18, 2), (18, 18)), "c": ((18, 18), (18, 34)),
    "d": ((2, 34), (18, 34)), "e": ((2, 18), (2, 34)), "f": ((2, 2), (2, 18)),
    "g": ((2, 18), (18, 18)),
}
_DIGITS = ("abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abfgcd")


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def device_ok(user):
    """Is this request coming from the admin account's trusted device?"""
    token = request.cookies.get(DEVICE_COOKIE, "")
    trusted = user.get("admin_device_hash")
    return bool(token and trusted) and hmac.compare_digest(_digest(token), trusted)


def random_code():
    return "".join(secrets.choice("0123456789") for _ in range(CAPTCHA_LENGTH))


def _keyed(code):
    # The session cookie is readable by its owner, so store a keyed digest only.
    return hmac.new(current_app.config["SECRET_KEY"].encode(), code.encode(), "sha256").hexdigest()


def captcha_svg(code):
    """Draw digits as jittered strokes, so the answer is not text in the page."""
    jitter = lambda spread=2.2: random.uniform(-spread, spread)  # noqa: E731
    lines = []
    for index, digit in enumerate(code):
        left, top = 14 + index * 34 + jitter(4), 12 + jitter(5)
        tilt = jitter(0.16)
        for name in _DIGITS[int(digit)]:
            (x1, y1), (x2, y2) = _SEGMENTS[name]
            lines.append((left + x1 - tilt * y1 + jitter(), top + y1 + jitter(),
                          left + x2 - tilt * y2 + jitter(), top + y2 + jitter(), 3.2))
    for _ in range(6):
        lines.append((random.uniform(0, 190), random.uniform(0, 62),
                      random.uniform(0, 190), random.uniform(0, 62), 1.2))
    random.shuffle(lines)
    body = "".join(
        f'<path d="M{a:.1f} {b:.1f}L{c:.1f} {d:.1f}" stroke-width="{w}"/>' for a, b, c, d, w in lines
    )
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="190" height="62" viewBox="0 0 190 62" '
            'role="img" aria-label="CAPTCHA digits"><rect width="190" height="62" rx="8" fill="#eef4ec"/>'
            f'<g stroke="#1e5631" stroke-linecap="round" fill="none">{body}</g></svg>')


def begin(user, remember, next_url):
    """Park a password-verified admin until the PIN and CAPTCHA are checked."""
    session.clear()
    session["pending_admin"] = {
        "uid": user["user_id"], "pw": password_stamp(user["password_hash"]),
        "remember": bool(remember), "next": next_url, "at": int(time.time()),
    }
    return redirect(url_for("admin_gate.verify"))


def _pending_user():
    pending = session.get("pending_admin")
    if not pending or time.time() - pending["at"] > PENDING_SECONDS:
        return None, None
    user = db.one("SELECT * FROM users WHERE user_id = %s", (pending["uid"],))
    if not user or user["role"] != "admin" or password_stamp(user["password_hash"]) != pending["pw"]:
        return None, None
    return user, pending


@bp.route("/admin/verify", methods=["GET", "POST"])
def verify():
    from . import auth  # imported here: auth also imports this module

    user, pending = _pending_user()
    if not user:
        session.pop("pending_admin", None)
        flash("Please log in again.", "info")
        return redirect(url_for("auth.login"))

    setup = not user["admin_pin_hash"]
    key, locked = f"pin:{user['email']}", 0

    if request.method == "POST":
        locked = auth._locked_until(key, "")
        pin = request.form.get("pin", "").strip()
        expected = session.pop("captcha", "")  # each CAPTCHA works once
        answer = request.form.get("captcha", "").strip()
        if locked:
            flash(f"Too many failed attempts. Please wait {locked} minute(s).", "error")
        elif not expected or not hmac.compare_digest(_keyed(answer), expected):
            auth._record_failure(key, "")
            flash("The CAPTCHA digits did not match. Try the new picture.", "error")
        elif setup and not (len(pin) == 6 and pin.isascii() and pin.isdigit()
                            and len(set(pin)) > 1 and pin not in ("123456", "654321")):
            flash("Choose a 6-digit PIN that is not a simple pattern.", "warning")
        elif setup and pin != request.form.get("pin_confirm", "").strip():
            flash("The two PINs do not match.", "warning")
        elif not setup and not check_password_hash(user["admin_pin_hash"], pin):
            auth._record_failure(key, "")
            db.audit(user["user_id"], "users", user["user_id"], "login_pin_failed")
            flash("Wrong PIN.", "error")
        else:
            return _trust_this_device(user, pending, pin if setup else None)

    code = random_code()
    session["captcha"] = _keyed(code)
    return render_template("admin_verify.html", setup=setup, captcha=captcha_svg(code))


def _trust_this_device(user, pending, new_pin):
    from . import auth

    token = secrets.token_urlsafe(32)
    pin_hash = generate_password_hash(new_pin) if new_pin else user["admin_pin_hash"]
    db.get_db().execute(
        "UPDATE users SET admin_device_hash = %s, admin_pin_hash = %s WHERE user_id = %s",
        (_digest(token), pin_hash, user["user_id"]),
    )
    auth._clear_failures(f"pin:{user['email']}", "")
    auth._touch_last_login(user["user_id"])
    db.audit(user["user_id"], "users", user["user_id"], "admin_device_trusted")
    auth.sign_in(user["user_id"], user["password_hash"], remember=pending["remember"])
    flash("This is now the admin device. Any other admin sign-in has been ended.", "success")
    response = redirect(safe_next(pending["next"], url_for("tools.admin_hub")))
    response.set_cookie(
        DEVICE_COOKIE, token, max_age=DEVICE_DAYS * 86400, httponly=True, samesite="Lax",
        secure=current_app.config["SESSION_COOKIE_SECURE"],
    )
    return response
