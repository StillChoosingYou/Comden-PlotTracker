from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import psycopg
from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, url_for

from . import crops, db, qr
from .auth import admin_required, client_only, login_required
from .web import safe_next

bp = Blueprint("plots", __name__)

MANILA = timezone(timedelta(hours=8))

SAMPLE_PLOTS = [
    ("A1", "12.00", "full", "Zone A", 0, 0, "Loam", True, "Near east gate and tool shed."),
    ("A2", "12.00", "full", "Zone A", 0, 1, "Loam", True, "Raised timber bed, great drainage."),
    ("A3", "10.00", "full", "Zone A", 0, 2, "Sandy loam", True, "Ideal for root crops and tomatoes."),
    ("A4", "10.00", "partial", "Zone A", 0, 3, "Loam", True, "Morning sun, shaded after 3 PM."),
    ("B1", "15.00", "full", "Zone B", 1, 0, "Clay loam", True, "Corner trellis frame installed."),
    ("B2", "15.00", "full", "Zone B", 1, 1, "Loam", True, "Direct spigot access."),
    ("B3", "12.50", "partial", "Zone B", 1, 2, "Loam", True, "Good for pechay and leafy greens."),
    ("B4", "12.50", "partial", "Zone B", 1, 3, "Rich compost", True, "Fresh compost amended."),
    ("C1", "8.00", "partial", "Zone C", 2, 0, "Loam", False, "Use watering can from central cistern."),
    ("C2", "8.00", "shade", "Zone C", 2, 1, "Humus-rich", True, "Best for herbs, mint, and kangkong."),
    ("C3", "9.00", "shade", "Zone C", 2, 2, "Loam", True, "Under mango canopy."),
    ("C4", "9.00", "full", "Zone C", 2, 3, "Sandy loam", True, "Open bed near compost bay."),
]


def today():
    return datetime.now(MANILA).date()


def form_date(name, required=True):
    value = request.form.get(name, "").strip()
    if not value and not required:
        return None
    return date.fromisoformat(value)  # ValueError on bad input


def form_int(name, default=None):
    raw = request.form.get(name, "").strip()
    if not raw:
        return default
    value = int(raw)
    if not 0 <= value <= 999:
        raise ValueError("Out of range")
    return value


def form_decimal(name, required=False):
    raw = request.form.get(name, "").strip()
    if not raw:
        if required:
            raise ValueError("Missing decimal")
        return None
    val = Decimal(raw)
    if not val.is_finite() or not 0 <= val <= Decimal("99999.99"):
        raise ValueError("Out of range")
    return val


def get_plot(plot_id):
    return db.one("SELECT * FROM plot WHERE plot_id = %s", (plot_id,)) or abort(404)


def back(plot_id):
    return redirect(url_for("plots.detail", plot_id=plot_id))


def fetch_board_plots(now=None):
    now = now or today()
    return db.query(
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
          END AS state,
          (SELECT count(*) FROM waitlist w
             WHERE w.plot_id = p.plot_id AND w.status = 'waiting') AS waitlist_count
        FROM plot p
        ORDER BY p.zone, p.code
        """,
        {"today": now},
    )


def summarize_plots(plots):
    counts = {"Available": 0, "Pending": 0, "Occupied": 0, "Maintenance": 0}
    sun_counts = {"full": 0, "partial": 0, "shade": 0}
    total_area = Decimal("0")
    zones = []
    for p in plots:
        counts[p["state"]] = counts.get(p["state"], 0) + 1
        sun_counts[p["sun_exposure"]] = sun_counts.get(p["sun_exposure"], 0) + 1
        total_area += p["size_sqm"]
        if p["zone"] not in zones:
            zones.append(p["zone"])
    total = len(plots)
    usable = total - counts["Maintenance"]
    util_pct = round((counts["Occupied"] / usable) * 100) if usable else 0
    return {
        "total": total,
        "counts": counts,
        "sun_counts": sun_counts,
        "total_area": total_area,
        "util_pct": util_pct,
        "zones": sorted(zones),
        "total_waitlist": sum(p["waitlist_count"] for p in plots),
    }


@bp.get("/help")
def help_page():
    return render_template("help.html")


@bp.get("/")
def board():
    if g.user is None:
        return redirect(url_for("client.home"))
    now = today()
    plots = fetch_board_plots(now)
    stats = summarize_plots(plots)
    return render_template("board.html", plots=plots, stats=stats, today=now)


@bp.post("/plots")
@admin_required
def add_plot():
    code = request.form.get("code", "").strip().upper()
    zone = request.form.get("zone", "Zone A").strip() or "Zone A"
    soil = request.form.get("soil_type", "").strip()
    notes = request.form.get("notes", "").strip()
    water = request.form.get("water_access") in ("1", "on", "true", None)
    if "water_present" in request.form:
        water = request.form.get("water_access") in ("1", "on", "true")
    try:
        if not code:
            raise ValueError
        row_pos = form_int("row_pos")
        col_pos = form_int("col_pos")
        size = form_decimal("size_sqm", required=True)
        row = db.one(
            "INSERT INTO plot (code, size_sqm, sun_exposure, zone, row_pos, col_pos,"
            " soil_type, water_access, notes)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING plot_id",
            (
                code,
                size,
                request.form.get("sun_exposure"),
                zone,
                row_pos,
                col_pos,
                soil,
                water,
                notes,
            ),
        )
    except psycopg.errors.UniqueViolation:
        flash("That plot code already exists.", "warning")
    except (ValueError, InvalidOperation, psycopg.DataError, psycopg.IntegrityError):
        flash("Enter a code, a size above zero and a sun exposure.", "error")
    else:
        db.audit(g.user["user_id"], "plot", row["plot_id"], "created")
        flash(f"Plot {code} added.", "success")
    return redirect(url_for("plots.board"))


@bp.post("/plots/bulk")
@admin_required
def bulk_add_plots():
    prefix = request.form.get("prefix", "A").strip().upper()
    zone = request.form.get("zone", "Zone A").strip() or "Zone A"
    sun = request.form.get("sun_exposure", "full")
    soil = request.form.get("soil_type", "").strip()
    water = request.form.get("water_access") in ("1", "on", "true")
    try:
        start_num = max(1, int(request.form.get("start_num", "1")))
        count = int(request.form.get("count", "4"))
        if not prefix or not (1 <= count <= 50):
            raise ValueError
        size = form_decimal("size_sqm", required=True)
        if not size or size <= 0:
            raise ValueError
        base_row = form_int("row_pos", 0) or 0
        cols = max(1, min(12, form_int("cols", 4) or 4))
    except (ValueError, InvalidOperation):
        flash("Enter a valid prefix, count (1–50), and positive size.", "error")
        return redirect(url_for("plots.board"))

    created = 0
    for i in range(count):
        code = f"{prefix}{start_num + i}"
        r = base_row + (i // cols)
        c = i % cols
        try:
            row = db.one(
                "INSERT INTO plot (code, size_sqm, sun_exposure, zone, row_pos, col_pos,"
                " soil_type, water_access)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING plot_id",
                (code, size, sun, zone, r, c, soil, water),
            )
            db.audit(g.user["user_id"], "plot", row["plot_id"], "created")
            created += 1
        except psycopg.errors.UniqueViolation:
            continue
    flash(f"Created {created} plot(s).", "success" if created else "warning")
    return redirect(url_for("plots.board"))


@bp.post("/plots/seed")
@admin_required
def seed_plots():
    created = 0
    for code, size, sun, zone, r, c, soil, water, notes in SAMPLE_PLOTS:
        try:
            row = db.one(
                "INSERT INTO plot (code, size_sqm, sun_exposure, zone, row_pos, col_pos,"
                " soil_type, water_access, notes)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING plot_id",
                (code, size, sun, zone, r, c, soil, water, notes),
            )
            db.audit(g.user["user_id"], "plot", row["plot_id"], "seeded")
            created += 1
        except psycopg.errors.UniqueViolation:
            continue
    if created:
        flash(f"Added {created} sample garden plots across Zones A–C.", "success")
    else:
        flash("Sample plots already exist.", "info")
    return redirect(url_for("plots.board"))


@bp.post("/plots/<int:plot_id>/edit")
@admin_required
def edit_plot(plot_id):
    get_plot(plot_id)
    code = request.form.get("code", "").strip().upper()
    zone = request.form.get("zone", "Zone A").strip() or "Zone A"
    soil = request.form.get("soil_type", "").strip()
    notes = request.form.get("notes", "").strip()
    water = request.form.get("water_access") in ("1", "on", "true")
    try:
        if not code:
            raise ValueError
        row_pos = form_int("row_pos")
        col_pos = form_int("col_pos")
        size = form_decimal("size_sqm", required=True)
        db.get_db().execute(
            "UPDATE plot SET code = %s, size_sqm = %s, sun_exposure = %s, zone = %s,"
            " row_pos = %s, col_pos = %s, soil_type = %s, water_access = %s, notes = %s"
            " WHERE plot_id = %s",
            (
                code,
                size,
                request.form.get("sun_exposure"),
                zone,
                row_pos,
                col_pos,
                soil,
                water,
                notes,
                plot_id,
            ),
        )
    except psycopg.errors.UniqueViolation:
        flash("Another plot already uses that code.", "warning")
    except (ValueError, InvalidOperation, psycopg.DataError, psycopg.IntegrityError):
        flash("Check plot code, size, and coordinates.", "error")
    else:
        db.audit(g.user["user_id"], "plot", plot_id, "updated")
        flash(f"Plot {code} updated.", "success")
    return back(plot_id)


@bp.post("/plots/<int:plot_id>/delete")
@admin_required
def delete_plot(plot_id):
    plot = get_plot(plot_id)
    has_assign = db.one("SELECT 1 FROM assignment WHERE plot_id = %s LIMIT 1", (plot_id,))
    if has_assign:
        flash("Cannot delete a plot that has assignment history. Mark it for maintenance instead.", "warning")
        return back(plot_id)
    with db.get_db().transaction():
        db.get_db().execute("DELETE FROM waitlist WHERE plot_id = %s", (plot_id,))
        db.get_db().execute("UPDATE ticket SET plot_id = NULL WHERE plot_id = %s", (plot_id,))
        db.get_db().execute("UPDATE reminder SET plot_id = NULL WHERE plot_id = %s", (plot_id,))
        db.get_db().execute("DELETE FROM plot WHERE plot_id = %s", (plot_id,))
        db.audit(g.user["user_id"], "plot", plot_id, "deleted")
    flash(f"Plot {plot['code']} deleted.", "info")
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
    flash(f"Plot marked as {condition}.", "info")
    return back(plot_id)


@bp.get("/plots/<int:plot_id>")
@login_required
def detail(plot_id):
    plot = get_plot(plot_id)
    now = today()
    admin = g.user["role"] == "admin"
    params = {"plot": plot_id, "admin": admin, "me": g.user["user_id"], "today": now}

    state_row = db.one(
        """
        SELECT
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
        FROM plot p WHERE p.plot_id = %(plot)s
        """,
        params,
    )
    plot_state = state_row["state"] if state_row else "Available"

    # Gardeners see only their own applications and logs.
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
        SELECT l.*, u.full_name, a.user_id FROM planting_log l
        JOIN assignment a USING (assignment_id) JOIN users u USING (user_id)
        WHERE a.plot_id = %(plot)s AND (%(admin)s OR a.user_id = %(me)s)
        ORDER BY l.planted_on DESC, l.log_id DESC
        """,
        params,
    )

    # Privacy-safe aggregate history for the Crop Rotation Advisor (no user names/notes).
    rotation_history = db.query(
        """
        SELECT l.crop_name, l.crop_family, l.planted_on
        FROM planting_log l
        JOIN assignment a USING (assignment_id)
        WHERE a.plot_id = %s
        ORDER BY l.planted_on DESC, l.log_id DESC
        LIMIT 8
        """,
        (plot_id,),
    )
    rotation = crops.analyze_plot_rotation(rotation_history, plot["sun_exposure"])

    # Waitlist context
    waitlist_mine = db.one(
        "SELECT * FROM waitlist WHERE plot_id = %s AND user_id = %s AND status IN ('waiting', 'notified')"
        " ORDER BY created_at DESC LIMIT 1",
        (plot_id, g.user["user_id"]),
    )
    waitlist_pos = None
    if waitlist_mine and waitlist_mine["status"] == "waiting":
        pos_row = db.one(
            "SELECT count(*) AS pos FROM waitlist WHERE plot_id = %s AND status = 'waiting'"
            " AND (created_at < %s OR (created_at = %s AND waitlist_id <= %s))",
            (plot_id, waitlist_mine["created_at"], waitlist_mine["created_at"], waitlist_mine["waitlist_id"]),
        )
        waitlist_pos = pos_row["pos"] if pos_row else None

    waitlist_queue = []
    if admin:
        waitlist_queue = db.query(
            """
            SELECT w.*, u.full_name, u.email
            FROM waitlist w JOIN users u USING (user_id)
            WHERE w.plot_id = %s AND w.status IN ('waiting', 'notified')
            ORDER BY w.created_at ASC
            """,
            (plot_id,),
        )
    waitlist_count_row = db.one(
        "SELECT count(*) AS c FROM waitlist WHERE plot_id = %s AND status = 'waiting'",
        (plot_id,),
    )
    waitlist_count = waitlist_count_row["c"] if waitlist_count_row else 0

    tickets = db.query(
        """
        SELECT t.*, u.full_name AS reporter_name
        FROM ticket t JOIN users u ON u.user_id = t.reporter_id
        WHERE t.plot_id = %(plot)s AND (%(admin)s OR t.reporter_id = %(me)s)
        ORDER BY t.created_at DESC
        """,
        params,
    )

    plot_url = url_for("plots.detail", plot_id=plot_id, _external=True)
    qr_inline = qr.qr_svg(plot_url, box=160)

    return render_template(
        "plot.html",
        plot=plot,
        plot_state=plot_state,
        assignments=assignments,
        logs=logs,
        rotation=rotation,
        family_suggestions=crops.family_suggestions(),
        waitlist_mine=waitlist_mine,
        waitlist_pos=waitlist_pos,
        waitlist_queue=waitlist_queue,
        waitlist_count=waitlist_count,
        tickets=tickets,
        qr_inline=qr_inline,
        plot_url=plot_url,
        today=now,
    )


@bp.get("/plots/<int:plot_id>/qr")
@admin_required
def plot_qr(plot_id):
    plot = get_plot(plot_id)
    plot_url = url_for("plots.detail", plot_id=plot_id, _external=True)
    if request.args.get("format") == "svg":
        svg = qr.qr_svg(plot_url, box=320)
        return Response(
            svg,
            mimetype="image/svg+xml",
            headers={"Content-Disposition": f'inline; filename="plot-{plot["code"]}.svg"'},
        )
    svg = qr.qr_svg(plot_url, box=240)
    return render_template("qr_label.html", plot=plot, qr_svg=svg, plot_url=plot_url)


@bp.get("/plots/qr-sheet")
@admin_required
def qr_sheet():
    plots = fetch_board_plots()
    items = []
    for p in plots:
        plot_url = url_for("plots.detail", plot_id=p["plot_id"], _external=True)
        items.append({"plot": p, "svg": qr.qr_svg(plot_url, box=140), "url": plot_url})
    return render_template("qr_sheet.html", items=items)


@bp.post("/plots/<int:plot_id>/apply")
@client_only
def apply(plot_id):
    if get_plot(plot_id)["condition"] == "maintenance":
        flash("This plot is under maintenance.", "warning")
        return back(plot_id)
    try:
        start = form_date("start_date")
        end = form_date("end_date", required=False)
    except ValueError:
        flash("Enter valid dates.", "error")
        return back(plot_id)
    if (end and end <= start) or (end and end <= today()):
        flash("The end date must be after the start date and in the future.", "warning")
        return back(plot_id)
    if db.one(
        "SELECT 1 FROM assignment WHERE plot_id = %s AND user_id = %s"
        " AND status IN ('pending', 'approved')"
        " AND daterange(start_date, end_date) && daterange(%s::date, %s::date)",
        (plot_id, g.user["user_id"], start, end),
    ):
        flash("You already have a request or assignment for those dates.", "warning")
        return back(plot_id)
    row = db.one(
        "INSERT INTO assignment (user_id, plot_id, start_date, end_date)"
        " VALUES (%s, %s, %s, %s) RETURNING assignment_id",
        (g.user["user_id"], plot_id, start, end),
    )
    db.audit(g.user["user_id"], "assignment", row["assignment_id"], "requested")
    flash("Request sent. An admin will review it.", "success")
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
        flash("This plot is under maintenance.", "warning")
        return redirect(safe_next(request.form.get("next"), url_for("plots.detail", plot_id=a["plot_id"])))
    try:
        with db.get_db().transaction():
            row = db.one(
                "UPDATE assignment SET status = %s, approved_by = %s"
                " WHERE assignment_id = %s AND status = 'pending' RETURNING assignment_id",
                (status, g.user["user_id"], assignment_id),
            )
            if row:
                db.audit(g.user["user_id"], "assignment", assignment_id, status)
                if status == "approved":
                    db.get_db().execute(
                        "UPDATE waitlist SET status = 'fulfilled' WHERE plot_id = %s"
                        " AND user_id = %s AND status IN ('waiting', 'notified')",
                        (a["plot_id"], a["user_id"]),
                    )
    except (psycopg.errors.ExclusionViolation, psycopg.errors.DeadlockDetected):
        flash("Conflict: the plot is already assigned for some of those dates.", "error")
    else:
        flash(
            f"Request {status}." if row else "That request was already handled.",
            "success" if (row and status == "approved") else "info",
        )
    return redirect(safe_next(request.form.get("next"), url_for("plots.detail", plot_id=a["plot_id"])))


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
        waiting = db.one(
            "SELECT count(*) AS c FROM waitlist WHERE plot_id = %s AND status = 'waiting'",
            (a["plot_id"],),
        )
        if g.user["role"] == "admin" and waiting and waiting["c"] > 0:
            flash(
                f"Released. {waiting['c']} gardener(s) are on the waitlist for this plot.",
                "info",
            )
        else:
            flash("Released.", "info")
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
        flash("Enter valid dates.", "error")
        return back(a["plot_id"])
    if not crop or not (a["start_date"] <= planted <= now) or (harvest and harvest < planted):
        flash("Enter a crop, a planting date within your assignment and a later harvest date.", "warning")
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
    flash("Planting recorded.", "success")
    return back(a["plot_id"])


@bp.post("/logs/<int:log_id>/update")
@login_required
def update_log(log_id):
    log = db.one(
        "SELECT l.*, a.user_id, a.plot_id FROM planting_log l"
        " JOIN assignment a USING (assignment_id) WHERE l.log_id = %s",
        (log_id,),
    ) or abort(404)
    if g.user["role"] != "admin" and log["user_id"] != g.user["user_id"]:
        abort(403)
    status = request.form.get("status", "growing")
    if status not in ("growing", "harvested", "failed"):
        abort(400)
    try:
        harvested_on = form_date("harvested_on", required=False)
        yield_kg = form_decimal("yield_kg", required=False)
    except (ValueError, InvalidOperation):
        flash("Enter a valid harvest date and non-negative yield (kg).", "error")
        return back(log["plot_id"])
    if status == "harvested":
        harvested_on = harvested_on or today()
        if not log["planted_on"] <= harvested_on <= today():
            flash("The harvest date must be between the planting date and today.", "warning")
            return back(log["plot_id"])
    else:
        harvested_on = yield_kg = None
    db.get_db().execute(
        "UPDATE planting_log SET status = %s, harvested_on = %s, yield_kg = %s, notes = %s"
        " WHERE log_id = %s",
        (status, harvested_on, yield_kg, request.form.get("notes", log["notes"]).strip(), log_id),
    )
    db.audit(g.user["user_id"], "planting_log", log_id, status)
    flash("Planting log updated.", "success")
    return back(log["plot_id"])


@bp.post("/logs/<int:log_id>/delete")
@login_required
def delete_log(log_id):
    log = db.one(
        "SELECT l.log_id, a.user_id, a.plot_id FROM planting_log l"
        " JOIN assignment a USING (assignment_id) WHERE l.log_id = %s",
        (log_id,),
    ) or abort(404)
    if g.user["role"] != "admin" and log["user_id"] != g.user["user_id"]:
        abort(403)
    db.get_db().execute("DELETE FROM planting_log WHERE log_id = %s", (log_id,))
    db.audit(g.user["user_id"], "planting_log", log_id, "deleted")
    flash("Planting entry removed.", "info")
    return back(log["plot_id"])
