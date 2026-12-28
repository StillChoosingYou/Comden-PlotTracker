"""Real-time updates: open pages poll a small signature and refresh when it changes.

Polling is used because the app runs on serverless functions, which cannot hold
a WebSocket open.
"""
import hashlib
from datetime import datetime, timedelta, timezone

from flask import Blueprint, g
from flask.sessions import SecureCookieSessionInterface

from . import db

bp = Blueprint("live", __name__)

MANILA = timezone(timedelta(hours=8))


class SessionInterface(SecureCookieSessionInterface):
    """Background polling must not keep an unattended login alive."""

    def should_set_cookie(self, app, session):
        from flask import request

        return request.endpoint != "live.version" and super().should_set_cookie(app, session)


def live_version():
    """Changes whenever something this viewer could see on a page changes."""
    row = db.one(
        """
        SELECT
          (SELECT COALESCE(max(audit_id), 0) FROM audit_log
             WHERE table_name <> 'reminder'
               AND action NOT LIKE 'login%%' AND action <> 'logout') AS changes,
          (SELECT COALESCE(string_agg(reminder_id::text || is_done::text, ',' ORDER BY reminder_id), '')
             FROM reminder WHERE user_id = %s) AS reminders
        """,
        (g.user["user_id"] if g.user else None,),
    )
    today = datetime.now(MANILA).date()  # plot states and the quote change at midnight
    raw = f"{row['changes']}|{row['reminders']}|{today}|{g.user['role'] if g.user else ''}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


@bp.get("/live/version")
def version():
    return {"version": live_version()}, {"Cache-Control": "no-store"}
