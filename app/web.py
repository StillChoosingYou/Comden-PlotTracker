"""Small request helpers shared by the blueprints."""
import hashlib

from flask import url_for


def safe_next(raw, fallback=None):
    """Return `raw` only if it is a path on this site, else the fallback."""
    value = (raw or "").strip()
    if (value.startswith("/") and not value.startswith("//")
            and "\\" not in value and value.isprintable()):
        return value
    return fallback or url_for("plots.board")


def password_stamp(password_hash):
    """Changes whenever the password does, so old sessions stop working."""
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]
