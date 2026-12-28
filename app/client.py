"""Client (gardener) site: the shareable entry link and the personal home page."""

from flask import Blueprint, current_app, flash, g, redirect, render_template, url_for

from . import db, qr
from .auth import admin_required
from .plots import fetch_board_plots, today

bp = Blueprint("client", __name__)


def client_link():
    """Absolute address of the client site, as shared by the admin."""
    options = {"_external": True}
    if current_app.config["SESSION_COOKIE_SECURE"]:  # hosted: always share https
        options["_scheme"] = "https"
    return url_for("client.home", **options)


@bp.get("/client")
def home():
    if g.user is None:
        return render_template("client_welcome.html", plots=fetch_board_plots())
    if g.user["role"] == "admin":
        flash("You are signed in as admin. To see the client site, open the link in a private window.", "info")
        return redirect(url_for("tools.admin_hub"))

    now = today()
    me = g.user["user_id"]
    assignments = db.query(
        """
        SELECT a.*, p.code AS plot_code, p.zone,
          a.status = 'approved' AND a.start_date <= %(today)s::date AS active
        FROM assignment a JOIN plot p USING (plot_id)
        WHERE a.user_id = %(me)s AND a.status IN ('pending', 'approved')
          AND (a.end_date IS NULL OR a.end_date > %(today)s::date)
        ORDER BY a.status, a.start_date
        """,
        {"me": me, "today": now},
    )
    crops = db.query(
        """
        SELECT l.crop_name, l.harvest_due, p.plot_id, p.code AS plot_code
        FROM planting_log l
        JOIN assignment a USING (assignment_id)
        JOIN plot p USING (plot_id)
        WHERE a.user_id = %s AND l.status = 'growing'
        ORDER BY l.harvest_due ASC NULLS LAST
        LIMIT 8
        """,
        (me,),
    )
    counts = db.one(
        """
        SELECT
          (SELECT count(*) FROM waitlist
             WHERE user_id = %(me)s AND status IN ('waiting', 'notified')) AS waiting,
          (SELECT count(*) FROM ticket
             WHERE reporter_id = %(me)s AND status IN ('open', 'in_progress')) AS tickets
        """,
        {"me": me},
    )
    available = [p for p in fetch_board_plots(now) if p["state"] == "Available"]
    return render_template(
        "client_home.html",
        assignments=assignments,
        crops=crops,
        counts=counts,
        available=available,
        today=now,
    )


@bp.get("/admin/client-link")
@admin_required
def link_page():
    link = client_link()
    row = db.one("SELECT count(*) AS c FROM users WHERE role = 'gardener'")
    return render_template(
        "client_link.html", link=link, qr_svg=qr.qr_svg(link, box=240), clients=row["c"]
    )
