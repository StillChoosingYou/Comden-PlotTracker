from datetime import date, datetime, timedelta, timezone

import psycopg
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import db
from .auth import admin_required, login_required

bp = Blueprint("plots", __name__)

MANILA = timezone(timedelta(hours=8))


def today():
    return datetime.now(MANILA).date()


def form_date(name, required=True):
    value = request.form.get(name, "").strip()
    if not value and not required:
        return None
    return date.fromisoformat(value)  # ValueError on bad input


def get_plot(plot_id):
    return db.one("SELECT * FROM plot WHERE plot_id = %s", (plot_id,)) or abort(404)


def back(plot_id):
    return redirect(url_for("plots.detail", plot_id=plot_id))


@bp.get("/")
def board():
    now = today()
    plots = db.query(
        """
        SELECT p.*,
          CASE
            WHEN p.condition = 'maintenance' THEN 'Maintenance'
            WHEN EXISTS (SELECT 1 FROM assignment a WHERE a.plot_id = p.plot_id
                 AND a.status = 'approved'
                 AND daterange(a.start_date, a.end_date, '[)') @> %(today)s::date)
              THEN 'Occupied'
            WHEN EXISTS (SELECT 1 FROM assignment a WHERE a.plot_id = p.plot_id
                 AND a.status = 'pending'
                 AND (a.end_date IS NULL OR a.end_date > %(today)s::date))
              THEN 'Pending'
            ELSE 'Available'
          END AS state
        FROM plot p ORDER BY p.code
        """,
        {"today": now},
    )
    return render_template("board.html", plots=plots)


@bp.post("/plots")
@admin_required
def add_plot():
    code = request.form.get("code", "").strip().upper()
    try:
        if not code:
            raise ValueError
        row = db.one(
            "INSERT INTO plot (code, size_sqm, sun_exposure) VALUES (%s, %s, %s)"
            " RETURNING plot_id",
            (code, request.form.get("size_sqm"), request.form.get("sun_exposure")),
        )
    except psycopg.errors.UniqueViolation:
        flash("That plot code already exists.")
    except (ValueError, psycopg.DataError, psycopg.IntegrityError):
        flash("Enter a code, a size above zero and a sun exposure.")
    else:
        db.audit(g.user["user_id"], "plot", row["plot_id"], "created")
    return redirect(url_for("plots.board"))


@bp.post("/plots/<int:plot_id>/condition")
@admin_required
def set_condition(plot_id):
    get_plot(plot_id)
    condition = request.form.get("condition")
    if condition not in ("usable", "maintenance"):
        abort(400)
    db.get_db().execute("UPDATE plot SET condition = %s WHERE plot_id = %s", (condition, plot_id))
    db.audit(g.user["user_id"], "plot", plot_id, condition)
    return back(plot_id)


@bp.get("/plots/<int:plot_id>")
@login_required
def detail(plot_id):
    plot = get_plot(plot_id)
    admin = g.user["role"] == "admin"
    # Gardeners see only their own applications and logs.
    params = {"plot": plot_id, "admin": admin, "me": g.user["user_id"], "today": today()}
    assignments = db.query(
        """
        SELECT a.*, u.full_name,
          a.status = 'pending' AND EXISTS (
            SELECT 1 FROM assignment o
            WHERE o.plot_id = a.plot_id AND o.assignment_id <> a.assignment_id
              AND o.status IN ('pending', 'approved')
              AND daterange(o.start_date, o.end_date) && daterange(a.start_date, a.end_date)
          ) AS overlaps,
          a.status = 'approved' AND a.user_id = %(me)s
            AND daterange(a.start_date, a.end_date) @> %(today)s::date AS can_log
        FROM assignment a JOIN users u USING (user_id)
        WHERE a.plot_id = %(plot)s AND (%(admin)s OR a.user_id = %(me)s)
        ORDER BY a.start_date DESC, a.assignment_id DESC
        """,
        params,
    )
    logs = db.query(
        """
        SELECT l.*, u.full_name FROM planting_log l
        JOIN assignment a USING (assignment_id) JOIN users u USING (user_id)
        WHERE a.plot_id = %(plot)s AND (%(admin)s OR a.user_id = %(me)s)
        ORDER BY l.planted_on DESC, l.log_id DESC
        """,
        params,
    )
    return render_template(
        "plot.html", plot=plot, assignments=assignments, logs=logs, today=today()
    )


@bp.post("/plots/<int:plot_id>/apply")
@login_required
def apply(plot_id):
    if get_plot(plot_id)["condition"] == "maintenance":
        flash("This plot is under maintenance.")
        return back(plot_id)
    try:
        start = form_date("start_date")
        end = form_date("end_date", required=False)
    except ValueError:
        flash("Enter valid dates.")
        return back(plot_id)
    if (end and end <= start) or (end and end <= today()):
        flash("The end date must be after the start date and in the future.")
        return back(plot_id)
    if db.one(
        "SELECT 1 FROM assignment WHERE plot_id = %s AND user_id = %s"
        " AND status IN ('pending', 'approved')"
        " AND daterange(start_date, end_date) && daterange(%s::date, %s::date)",
        (plot_id, g.user["user_id"], start, end),
    ):
        flash("You already have a request or assignment for those dates.")
        return back(plot_id)
    row = db.one(
        "INSERT INTO assignment (user_id, plot_id, start_date, end_date)"
        " VALUES (%s, %s, %s, %s) RETURNING assignment_id",
        (g.user["user_id"], plot_id, start, end),
    )
    db.audit(g.user["user_id"], "assignment", row["assignment_id"], "requested")
    flash("Request sent. An admin will review it.")
    return back(plot_id)


def get_assignment(assignment_id):
    return (
        db.one("SELECT * FROM assignment WHERE assignment_id = %s", (assignment_id,))
        or abort(404)
    )


@bp.post("/assignments/<int:assignment_id>/<any(approve, reject):decision>")
@admin_required
def decide(assignment_id, decision):
    a = get_assignment(assignment_id)
    status = "approved" if decision == "approve" else "rejected"
    if status == "approved" and get_plot(a["plot_id"])["condition"] == "maintenance":
        flash("This plot is under maintenance.")
        return back(a["plot_id"])
    try:
        with db.get_db().transaction():
            row = db.one(
                "UPDATE assignment SET status = %s, approved_by = %s"
                " WHERE assignment_id = %s AND status = 'pending' RETURNING assignment_id",
                (status, g.user["user_id"], assignment_id),
            )
            if row:
                db.audit(g.user["user_id"], "assignment", assignment_id, status)
    except (psycopg.errors.ExclusionViolation, psycopg.errors.DeadlockDetected):
        flash("Conflict: the plot is already assigned for some of those dates.")
    else:
        flash(f"Request {status}." if row else "That request was already handled.")
    return back(a["plot_id"])


@bp.post("/assignments/<int:assignment_id>/release")
@login_required
def release(assignment_id):
    a = get_assignment(assignment_id)
    if g.user["role"] != "admin" and a["user_id"] != g.user["user_id"]:
        abort(403)
    now = today()
    # A started assignment ends today; one that never started keeps its dates.
    row = db.one(
        "UPDATE assignment SET status = 'released',"
        " end_date = CASE WHEN start_date < %(today)s::date"
        "   THEN LEAST(COALESCE(end_date, %(today)s::date), %(today)s::date)"
        "   ELSE end_date END"
        " WHERE assignment_id = %(id)s AND status IN ('pending', 'approved')"
        " RETURNING assignment_id",
        {"today": now, "id": assignment_id},
    )
    if row:
        db.audit(g.user["user_id"], "assignment", assignment_id, "released")
        flash("Released.")
    return back(a["plot_id"])


@bp.post("/assignments/<int:assignment_id>/log")
@login_required
def add_log(assignment_id):
    a = get_assignment(assignment_id)
    if a["user_id"] != g.user["user_id"]:
        abort(403)
    now = today()
    active = (
        a["status"] == "approved"
        and a["start_date"] <= now
        and (a["end_date"] is None or now < a["end_date"])
    )
    if not active:
        abort(403)
    crop = request.form.get("crop_name", "").strip()
    try:
        planted = form_date("planted_on")
        harvest = form_date("harvest_due", required=False)
    except ValueError:
        flash("Enter valid dates.")
        return back(a["plot_id"])
    if not crop or not (a["start_date"] <= planted <= now) or (harvest and harvest < planted):
        flash("Enter a crop, a planting date within your assignment and a later harvest date.")
        return back(a["plot_id"])
    row = db.one(
        "INSERT INTO planting_log"
        " (assignment_id, crop_name, crop_family, planted_on, harvest_due, notes)"
        " VALUES (%s, %s, %s, %s, %s, %s) RETURNING log_id",
        (
            assignment_id,
            crop,
            request.form.get("crop_family", "").strip(),
            planted,
            harvest,
            request.form.get("notes", "").strip(),
        ),
    )
    db.audit(g.user["user_id"], "planting_log", row["log_id"], "created")
    flash("Planting recorded.")
    return back(a["plot_id"])
