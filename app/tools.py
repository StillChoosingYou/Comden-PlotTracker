"""Advanced community garden tools: Map, Waitlist, Tickets, Reminders, Crops, Admin & Reports."""

import csv
import io
from datetime import date, timedelta

from flask import (
    Blueprint,
    Response,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from . import crops, db
from .auth import admin_required, client_only, login_required
from .plots import fetch_board_plots, form_date, get_plot, summarize_plots, today
from .web import safe_next

bp = Blueprint("tools", __name__)


def _form_plot_id():
    """Optional plot reference from a form; 404 if it names no real plot."""
    raw = request.form.get("plot_id", "").strip()
    if not raw:
        return None
    if not (raw.isascii() and raw.isdigit()):
        abort(400)
    return get_plot(int(raw))["plot_id"]


def _safe_csv_cell(value):
    s = "" if value is None else str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


# ---------------- Interactive Garden Map ----------------


@bp.get("/map")
@login_required
def garden_map():
    plots = fetch_board_plots()
    stats = summarize_plots(plots)

    # Auto-place any plots without row_pos/col_pos into a neat 4-column layout.
    placed = []
    auto_r, auto_c = 0, 0
    max_r, max_c = 2, 3
    # Saved positions that are unique keep their cell; the rest are auto-placed.
    used = set()
    for p in plots:
        item = dict(p)
        spot = (item["row_pos"], item["col_pos"])
        if spot in used or None in spot or not (0 <= spot[0] <= 200 and 0 <= spot[1] <= 20):
            item["row_pos"] = item["col_pos"] = None
        else:
            used.add(spot)
        placed.append(item)

    occupied_coords = set(used)
    for item in placed:
        if item["row_pos"] is None:
            while (auto_r, auto_c) in occupied_coords:
                auto_c += 1
                if auto_c >= 4:
                    auto_c = 0
                    auto_r += 1
            item["row_pos"] = auto_r
            item["col_pos"] = auto_c
            occupied_coords.add((auto_r, auto_c))
        max_r = max(max_r, item["row_pos"])
        max_c = max(max_c, item["col_pos"])

    grid_rows = max(3, max_r + 2)
    grid_cols = max(4, min(21, max_c + 2))
    cell_map = {(p["row_pos"], p["col_pos"]): p for p in placed}
    return render_template(
        "map.html",
        plots=placed,
        stats=stats,
        grid_rows=grid_rows,
        grid_cols=grid_cols,
        cell_map=cell_map,
    )


@bp.post("/map/positions")
@admin_required
def save_map_positions():
    data = request.get_json(silent=True) or {}
    positions = data.get("positions", []) if isinstance(data, dict) else None
    if not isinstance(positions, list):
        return jsonify({"ok": False, "error": "Invalid payload"}), 400
    updated = 0
    with db.get_db().transaction():
        for item in positions:
            try:
                pid = int(item["plot_id"])
                r = int(item["row_pos"])
                c = int(item["col_pos"])
            except (KeyError, TypeError, ValueError):
                continue
            if not (0 <= r <= 30 and 0 <= c <= 20):
                continue
            db.get_db().execute(
                "UPDATE plot SET row_pos = %s, col_pos = %s WHERE plot_id = %s",
                (r, c, pid),
            )
            updated += 1
        db.audit(g.user["user_id"], "plot", 0, "map_layout_saved")
    return jsonify({"ok": True, "updated": updated})


# ---------------- Waitlist ----------------


@bp.get("/waitlist")
@login_required
def waitlist_view():
    admin = g.user["role"] == "admin"
    if admin:
        entries = db.query(
            """
            SELECT w.*, p.code AS plot_code, p.zone, u.full_name, u.email,
              (SELECT count(*) FROM waitlist w2
                 WHERE w2.plot_id = w.plot_id AND w2.status = 'waiting'
                   AND (w2.created_at < w.created_at
                        OR (w2.created_at = w.created_at AND w2.waitlist_id <= w.waitlist_id)))
                AS position
            FROM waitlist w
            JOIN plot p USING (plot_id)
            JOIN users u USING (user_id)
            ORDER BY CASE w.status WHEN 'waiting' THEN 0 WHEN 'notified' THEN 1 ELSE 2 END,
                     w.created_at ASC
            """
        )
    else:
        entries = db.query(
            """
            SELECT w.*, p.code AS plot_code, p.zone, u.full_name,
              (SELECT count(*) FROM waitlist w2
                 WHERE w2.plot_id = w.plot_id AND w2.status = 'waiting'
                   AND (w2.created_at < w.created_at
                        OR (w2.created_at = w.created_at AND w2.waitlist_id <= w.waitlist_id)))
                AS position
            FROM waitlist w
            JOIN plot p USING (plot_id)
            JOIN users u USING (user_id)
            WHERE w.user_id = %s
            ORDER BY w.created_at DESC
            """,
            (g.user["user_id"],),
        )
    plots = fetch_board_plots()
    return render_template("waitlist.html", entries=entries, plots=plots, today=today())


@bp.post("/plots/<int:plot_id>/waitlist")
@client_only
def join_waitlist(plot_id):
    plot = get_plot(plot_id)
    exists = db.one(
        "SELECT 1 FROM waitlist WHERE plot_id = %s AND user_id = %s"
        " AND status IN ('waiting', 'notified')",
        (plot_id, g.user["user_id"]),
    )
    if exists:
        flash("You are already on the waitlist for this plot.", "info")
        return redirect(url_for("plots.detail", plot_id=plot_id))
    try:
        pref = form_date("preferred_start", required=False)
    except ValueError:
        flash("Enter a valid preferred start date.", "error")
        return redirect(url_for("plots.detail", plot_id=plot_id))
    notes = request.form.get("notes", "").strip()
    row = db.one(
        "INSERT INTO waitlist (user_id, plot_id, preferred_start, notes)"
        " VALUES (%s, %s, %s, %s) RETURNING waitlist_id",
        (g.user["user_id"], plot_id, pref, notes),
    )
    db.audit(g.user["user_id"], "waitlist", row["waitlist_id"], "joined")
    flash(f"Added to the waitlist for Plot {plot['code']}.", "success")
    return redirect(safe_next(request.form.get("next"), url_for("plots.detail", plot_id=plot_id)))


@bp.post("/waitlist/<int:waitlist_id>/status")
@login_required
def update_waitlist(waitlist_id):
    w = db.one("SELECT * FROM waitlist WHERE waitlist_id = %s", (waitlist_id,)) or abort(404)
    new_status = request.form.get("status", "")
    if new_status not in ("waiting", "notified", "fulfilled", "cancelled"):
        abort(400)
    if g.user["role"] != "admin":
        if w["user_id"] != g.user["user_id"] or new_status != "cancelled":
            abort(403)
    with db.get_db().transaction():
        changed = db.one(
            "UPDATE waitlist SET status = %s WHERE waitlist_id = %s AND status <> %s"
            " RETURNING user_id, plot_id",
            (new_status, waitlist_id, new_status),
        )
        if changed and new_status == "notified":
            plot = get_plot(changed["plot_id"])
            db.get_db().execute(
                "INSERT INTO reminder (user_id, plot_id, title, due_date, kind)"
                " VALUES (%s, %s, %s, %s, 'task')",
                (changed["user_id"], plot["plot_id"],
                 f"Plot {plot['code']} is open - send your request", today()),
            )
        if changed:
            db.audit(g.user["user_id"], "waitlist", waitlist_id, new_status)
    flash(f"Waitlist entry marked {new_status}.", "info")
    return redirect(safe_next(request.form.get("next"), url_for("tools.waitlist_view")))


# ---------------- Dispute & Maintenance Tickets ----------------


@bp.get("/tickets")
@login_required
def tickets_view():
    admin = g.user["role"] == "admin"
    status_filter = request.args.get("status", "all")
    sql = """
        SELECT t.*, p.code AS plot_code, u.full_name AS reporter_name
        FROM ticket t
        LEFT JOIN plot p ON p.plot_id = t.plot_id
        JOIN users u ON u.user_id = t.reporter_id
        WHERE (%(admin)s OR t.reporter_id = %(me)s)
    """
    params = {"admin": admin, "me": g.user["user_id"]}
    if status_filter in ("open", "in_progress", "resolved", "closed"):
        sql += " AND t.status = %(status)s"
        params["status"] = status_filter
    sql += """
        ORDER BY CASE t.status WHEN 'open' THEN 0 WHEN 'in_progress' THEN 1
                               WHEN 'resolved' THEN 2 ELSE 3 END,
                 CASE t.priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END,
                 t.created_at DESC
    """
    tickets = db.query(sql, params)
    plots = db.query("SELECT plot_id, code, zone FROM plot ORDER BY code")
    return render_template(
        "tickets.html",
        tickets=tickets,
        plots=plots,
        status_filter=status_filter,
    )


@bp.post("/tickets")
@login_required
def create_ticket():
    category = request.form.get("category", "maintenance")
    priority = request.form.get("priority", "normal")
    subject = request.form.get("subject", "").strip()
    description = request.form.get("description", "").strip()
    plot_id = _form_plot_id()
    if category not in ("dispute", "maintenance", "pest", "water", "other"):
        category = "other"
    if priority not in ("low", "normal", "high"):
        priority = "normal"
    if not subject:
        flash("Please enter a short subject for the ticket.", "warning")
    else:
        row = db.one(
            "INSERT INTO ticket (plot_id, reporter_id, category, priority, subject, description)"
            " VALUES (%s, %s, %s, %s, %s, %s) RETURNING ticket_id",
            (plot_id, g.user["user_id"], category, priority, subject, description),
        )
        db.audit(g.user["user_id"], "ticket", row["ticket_id"], "created")
        flash(f"Ticket #{row['ticket_id']} submitted.", "success")
    return redirect(safe_next(request.form.get("next"), url_for("tools.tickets_view")))


@bp.post("/tickets/<int:ticket_id>/update")
@admin_required
def update_ticket(ticket_id):
    db.one("SELECT 1 FROM ticket WHERE ticket_id = %s", (ticket_id,)) or abort(404)
    status = request.form.get("status", "open")
    resolution = request.form.get("resolution", "").strip()
    if status not in ("open", "in_progress", "resolved", "closed"):
        abort(400)
    db.get_db().execute(
        "UPDATE ticket SET status = %s, resolution = %s,"
        " resolved_at = CASE WHEN %s IN ('resolved', 'closed') THEN COALESCE(resolved_at, now())"
        "                    ELSE NULL END"
        " WHERE ticket_id = %s",
        (status, resolution, status, ticket_id),
    )
    db.audit(g.user["user_id"], "ticket", ticket_id, status)
    flash(f"Ticket #{ticket_id} marked {status.replace('_', ' ')}.", "success")
    return redirect(safe_next(request.form.get("next"), url_for("tools.tickets_view")))


# ---------------- Reminders & Auto Alerts ----------------


@bp.get("/reminders")
@login_required
def reminders_view():
    now = today()
    me = g.user["user_id"]
    reminders = db.query(
        """
        SELECT r.*, p.code AS plot_code
        FROM reminder r
        LEFT JOIN plot p ON p.plot_id = r.plot_id
        WHERE r.user_id = %s
        ORDER BY r.is_done ASC, r.due_date ASC, r.reminder_id DESC
        """,
        (me,),
    )
    harvests = db.query(
        """
        SELECT l.log_id, l.crop_name, l.harvest_due, p.plot_id, p.code AS plot_code
        FROM planting_log l
        JOIN assignment a USING (assignment_id)
        JOIN plot p USING (plot_id)
        WHERE a.user_id = %s AND l.status = 'growing' AND l.harvest_due IS NOT NULL
        ORDER BY l.harvest_due ASC
        LIMIT 20
        """,
        (me,),
    )
    expiring = db.query(
        """
        SELECT a.assignment_id, a.end_date, p.plot_id, p.code AS plot_code
        FROM assignment a
        JOIN plot p USING (plot_id)
        WHERE a.user_id = %s AND a.status = 'approved'
          AND a.end_date IS NOT NULL
          AND a.end_date >= %s AND a.end_date <= %s
        ORDER BY a.end_date ASC
        """,
        (me, now, now + timedelta(days=30)),
    )
    plots = db.query("SELECT plot_id, code FROM plot ORDER BY code")
    return render_template(
        "reminders.html",
        reminders=reminders,
        harvests=harvests,
        expiring=expiring,
        plots=plots,
        today=now,
    )


@bp.post("/reminders")
@login_required
def create_reminder():
    title = request.form.get("title", "").strip()
    kind = request.form.get("kind", "task")
    plot_id = _form_plot_id()
    if kind not in ("task", "watering", "harvest", "renewal", "inspection"):
        kind = "task"
    try:
        due = form_date("due_date")
    except ValueError:
        flash("Enter a valid due date.", "error")
        return redirect(url_for("tools.reminders_view"))
    if not title:
        flash("Enter a reminder title.", "warning")
        return redirect(url_for("tools.reminders_view"))
    row = db.one(
        "INSERT INTO reminder (user_id, plot_id, title, due_date, kind)"
        " VALUES (%s, %s, %s, %s, %s) RETURNING reminder_id",
        (g.user["user_id"], plot_id, title, due, kind),
    )
    db.audit(g.user["user_id"], "reminder", row["reminder_id"], "created")
    flash("Reminder saved.", "success")
    return redirect(url_for("tools.reminders_view"))


@bp.post("/reminders/<int:reminder_id>/toggle")
@login_required
def toggle_reminder(reminder_id):
    r = db.one("SELECT * FROM reminder WHERE reminder_id = %s", (reminder_id,)) or abort(404)
    if r["user_id"] != g.user["user_id"]:
        abort(403)
    db.get_db().execute(
        "UPDATE reminder SET is_done = NOT is_done WHERE reminder_id = %s",
        (reminder_id,),
    )
    return redirect(url_for("tools.reminders_view"))


@bp.post("/reminders/<int:reminder_id>/delete")
@login_required
def delete_reminder(reminder_id):
    r = db.one("SELECT * FROM reminder WHERE reminder_id = %s", (reminder_id,)) or abort(404)
    if r["user_id"] != g.user["user_id"]:
        abort(403)
    db.get_db().execute("DELETE FROM reminder WHERE reminder_id = %s", (reminder_id,))
    flash("Reminder deleted.", "info")
    return redirect(url_for("tools.reminders_view"))


# ---------------- Crop Rotation Advisor ----------------


@bp.get("/crops")
@login_required
def crops_guide():
    plots = fetch_board_plots()
    available_by_sun = {
        "full": [p for p in plots if p["state"] == "Available" and p["sun_exposure"] == "full"],
        "partial": [p for p in plots if p["state"] == "Available" and p["sun_exposure"] == "partial"],
        "shade": [p for p in plots if p["state"] == "Available" and p["sun_exposure"] == "shade"],
    }
    return render_template(
        "crops.html",
        groups=crops.ROTATION_GROUPS,
        available_by_sun=available_by_sun,
        today=today(),
    )


# ---------------- Admin Command Center, Audit & Users ----------------


@bp.get("/admin")
@admin_required
def admin_hub():
    now = today()
    pending = db.query(
        """
        SELECT a.*, p.code AS plot_code, p.zone, u.full_name, u.email,
          EXISTS (
            SELECT 1 FROM assignment o
            WHERE o.plot_id = a.plot_id AND o.assignment_id <> a.assignment_id
              AND o.status IN ('pending', 'approved')
              AND daterange(o.start_date, o.end_date) && daterange(a.start_date, a.end_date)
          ) AS overlaps
        FROM assignment a
        JOIN plot p USING (plot_id)
        JOIN users u USING (user_id)
        WHERE a.status = 'pending'
        ORDER BY a.start_date ASC, a.assignment_id ASC
        """
    )
    open_tickets = db.query(
        """
        SELECT t.*, p.code AS plot_code, u.full_name AS reporter_name
        FROM ticket t
        LEFT JOIN plot p ON p.plot_id = t.plot_id
        JOIN users u ON u.user_id = t.reporter_id
        WHERE t.status IN ('open', 'in_progress')
        ORDER BY CASE t.priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END,
                 t.created_at DESC
        LIMIT 8
        """
    )
    recent_audit = db.query(
        """
        SELECT a.*, u.full_name AS actor_name
        FROM audit_log a
        LEFT JOIN users u ON u.user_id = a.actor_id
        ORDER BY a.changed_at DESC
        LIMIT 12
        """
    )
    stats = summarize_plots(fetch_board_plots(now))
    counts = db.one(
        """
        SELECT
          (SELECT count(*) FROM users) AS users_cnt,
          (SELECT count(*) FROM waitlist WHERE status = 'waiting') AS waitlist_cnt,
          (SELECT count(*) FROM planting_log WHERE status = 'growing') AS active_crops,
          (SELECT count(*) FROM ticket WHERE status IN ('open', 'in_progress')) AS open_tix
        """
    )
    return render_template(
        "admin.html",
        pending=pending,
        open_tickets=open_tickets,
        recent_audit=recent_audit,
        stats=stats,
        counts=counts,
        today=now,
    )


@bp.get("/admin/audit")
@admin_required
def audit_view():
    table_filter = request.args.get("table", "all")
    q = request.args.get("q", "").strip().lower()
    sql = """
        SELECT a.*, u.full_name AS actor_name, u.email AS actor_email
        FROM audit_log a
        LEFT JOIN users u ON u.user_id = a.actor_id
        WHERE 1=1
    """
    params = []
    if table_filter != "all":
        sql += " AND a.table_name = %s"
        params.append(table_filter)
    if q:
        sql += " AND (lower(a.action) LIKE %s OR lower(COALESCE(u.full_name, '')) LIKE %s OR cast(a.record_id as text) = %s)"
        like = f"%{q}%"
        params.extend([like, like, q])
    sql += " ORDER BY a.changed_at DESC LIMIT 200"
    entries = db.query(sql, tuple(params))
    tables = ["plot", "assignment", "planting_log", "waitlist", "ticket", "reminder", "users"]
    return render_template(
        "audit.html",
        entries=entries,
        tables=tables,
        table_filter=table_filter,
        q=request.args.get("q", "").strip(),
    )


@bp.get("/admin/users")
@admin_required
def users_view():
    now = today()
    users = db.query(
        """
        SELECT u.user_id, u.full_name, u.email, u.role,
          (SELECT count(*) FROM assignment a
             WHERE a.user_id = u.user_id AND a.status = 'approved'
               AND daterange(a.start_date, a.end_date, '[)') @> %s::date) AS active_plots,
          (SELECT count(*) FROM assignment a WHERE a.user_id = u.user_id AND a.status = 'pending')
            AS pending_reqs,
          (SELECT count(*) FROM planting_log l JOIN assignment a USING (assignment_id)
             WHERE a.user_id = u.user_id) AS log_count
        FROM users u
        ORDER BY CASE u.role WHEN 'admin' THEN 0 ELSE 1 END, u.full_name ASC
        """,
        (now,),
    )
    return render_template("users.html", users=users)


@bp.post("/admin/users/<int:user_id>/role")
@admin_required
def change_role(user_id):
    new_role = request.form.get("role", "")
    if new_role not in ("admin", "gardener"):
        abort(400)
    if user_id == g.user["user_id"] and new_role != "admin":
        flash("You cannot remove your own admin role.", "warning")
        return redirect(url_for("tools.users_view"))
    db.get_db().execute("UPDATE users SET role = %s WHERE user_id = %s", (new_role, user_id))
    db.audit(g.user["user_id"], "users", user_id, f"role:{new_role}")
    flash("Account role updated.", "success")
    return redirect(url_for("tools.users_view"))


# ---------------- Reports & CSV Exports ----------------


@bp.get("/reports")
@admin_required
def reports_view():
    now = today()
    plots = fetch_board_plots(now)
    stats = summarize_plots(plots)

    zone_rows = db.query(
        """
        SELECT zone, count(*) AS total, COALESCE(sum(size_sqm), 0) AS area
        FROM plot GROUP BY zone ORDER BY zone
        """
    )
    monthly = db.query(
        """
        SELECT to_char(date_trunc('month', planted_on), 'YYYY-MM') AS ym,
               count(*) AS cnt
        FROM planting_log
        GROUP BY 1 ORDER BY 1 DESC LIMIT 8
        """
    )
    monthly = list(reversed(monthly))
    max_monthly = max((m["cnt"] for m in monthly), default=1) or 1

    top_crops = db.query(
        """
        SELECT crop_name, crop_family, count(*) AS cnt,
               COALESCE(sum(yield_kg), 0) AS total_yield
        FROM planting_log
        GROUP BY crop_name, crop_family
        ORDER BY cnt DESC, crop_name ASC
        LIMIT 8
        """
    )
    crop_totals = db.one(
        """
        SELECT count(*) AS total,
               count(*) FILTER (WHERE status = 'growing') AS growing,
               count(*) FILTER (WHERE status = 'harvested') AS harvested,
               count(*) FILTER (WHERE status = 'failed') AS failed,
               COALESCE(sum(yield_kg), 0) AS yield_kg
        FROM planting_log
        """
    )
    ticket_totals = db.one(
        """
        SELECT count(*) AS total,
               count(*) FILTER (WHERE status IN ('open', 'in_progress')) AS open_cnt,
               count(*) FILTER (WHERE status IN ('resolved', 'closed')) AS done_cnt
        FROM ticket
        """
    )

    # Family breakdown from classifier
    all_logs = db.query("SELECT crop_name, crop_family FROM planting_log")
    family_counts = {}
    for row in all_logs:
        grp = crops.classify_crop(row["crop_name"], row["crop_family"])
        label = grp["label"] if grp else "Other / Unclassified"
        family_counts[label] = family_counts.get(label, 0) + 1
    family_breakdown = sorted(family_counts.items(), key=lambda kv: -kv[1])

    return render_template(
        "reports.html",
        stats=stats,
        zone_rows=zone_rows,
        monthly=monthly,
        max_monthly=max_monthly,
        top_crops=top_crops,
        crop_totals=crop_totals,
        ticket_totals=ticket_totals,
        family_breakdown=family_breakdown,
        today=now,
    )


@bp.get("/reports/export/<any(plots, assignments, plantings, tickets, audit):kind>.csv")
@admin_required
def export_csv(kind):
    if kind == "plots":
        headers = ["plot_id", "code", "zone", "size_sqm", "sun_exposure", "condition", "soil_type", "water_access", "row_pos", "col_pos", "notes"]
        rows = db.query("SELECT * FROM plot ORDER BY zone, code")
    elif kind == "assignments":
        headers = ["assignment_id", "plot_code", "full_name", "email", "start_date", "end_date", "status"]
        rows = db.query(
            """
            SELECT a.assignment_id, p.code AS plot_code, u.full_name, u.email,
                   a.start_date, a.end_date, a.status
            FROM assignment a JOIN plot p USING (plot_id) JOIN users u USING (user_id)
            ORDER BY a.start_date DESC
            """
        )
    elif kind == "plantings":
        headers = ["log_id", "plot_code", "full_name", "crop_name", "crop_family", "planted_on", "harvest_due", "status", "harvested_on", "yield_kg", "notes"]
        rows = db.query(
            """
            SELECT l.log_id, p.code AS plot_code, u.full_name, l.crop_name, l.crop_family,
                   l.planted_on, l.harvest_due, l.status, l.harvested_on, l.yield_kg, l.notes
            FROM planting_log l
            JOIN assignment a USING (assignment_id)
            JOIN plot p USING (plot_id)
            JOIN users u USING (user_id)
            ORDER BY l.planted_on DESC
            """
        )
    elif kind == "tickets":
        headers = ["ticket_id", "plot_code", "reporter_name", "category", "priority", "subject", "status", "resolution", "created_at", "resolved_at"]
        rows = db.query(
            """
            SELECT t.ticket_id, p.code AS plot_code, u.full_name AS reporter_name,
                   t.category, t.priority, t.subject, t.status, t.resolution, t.created_at, t.resolved_at
            FROM ticket t
            LEFT JOIN plot p ON p.plot_id = t.plot_id
            JOIN users u ON u.user_id = t.reporter_id
            ORDER BY t.created_at DESC
            """
        )
    else:
        headers = ["audit_id", "changed_at", "actor_name", "table_name", "record_id", "action"]
        rows = db.query(
            """
            SELECT a.audit_id, a.changed_at, u.full_name AS actor_name,
                   a.table_name, a.record_id, a.action
            FROM audit_log a LEFT JOIN users u ON u.user_id = a.actor_id
            ORDER BY a.changed_at DESC
            """
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for r in rows:
        writer.writerow([_safe_csv_cell(r.get(h)) for h in headers])

    filename = f"comden-{kind}-{today().isoformat()}.csv"
    return Response(
        "\ufeff" + buf.getvalue(),  # byte-order mark so Excel reads UTF-8
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
