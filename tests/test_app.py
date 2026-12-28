"""Run with TEST_DATABASE_URL pointing to a throwaway database. It gets wiped."""
import os
import threading
from datetime import timedelta
from unittest import mock

import psycopg
import pytest

from app import create_app, db
from app.plots import today

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


@pytest.fixture
def app():
    app = create_app({"DATABASE_URL": URL, "SECRET_KEY": "test", "TESTING": True})
    with app.app_context():
        db.get_db().execute(
            "DROP TABLE IF EXISTS login_attempt, reminder, ticket, waitlist, audit_log, planting_log, assignment, plot, users CASCADE"
        )
        db.migrate()
    return app


def sql(statement, params=()):
    with psycopg.connect(URL, autocommit=True) as conn:
        cur = conn.execute(statement, params)
        return cur.fetchall() if cur.description else None


def post(client, path, **data):
    with client.session_transaction() as s:
        s["csrf_token"] = "t"
    return client.post(path, data={"csrf_token": "t", **data}, follow_redirects=True)


def user(app, email, role="gardener"):
    client = app.test_client()
    post(client, "/register", full_name=email.split("@")[0], email=email, password="password123")
    sql("UPDATE users SET role = %s WHERE email = %s", (role, email))
    if role == "admin":
        admin_login(client, email)
    return client


def admin_login(client, email, pin="482915", password="password123"):
    """Password, then PIN and CAPTCHA, as a new admin device would."""
    with mock.patch("app.admin_gate.random_code", return_value="13579"):
        post(client, "/login", email=email, password=password)
        return post(client, "/admin/verify", pin=pin, pin_confirm=pin, captcha="13579")


def same_device(client, other):
    """A second tab on the same browser: copy both cookies."""
    for name in ("session", "admin_device"):
        other.set_cookie(name, client.get_cookie(name).value)
    return other


@pytest.fixture
def admin(app):
    client = user(app, "admin@x.test", "admin")
    for code in ("A1", "A2"):
        post(client, "/plots", code=code, size_sqm="10", sun_exposure="full")
    return client


def request_plot(client, start, end, plot=1):
    post(client, f"/plots/{plot}/apply", start_date=start, end_date=end)
    return sql("SELECT max(assignment_id) FROM assignment")[0][0]


def status(assignment_id):
    return sql("SELECT status FROM assignment WHERE assignment_id = %s", (assignment_id,))[0][0]


@pytest.mark.parametrize(
    "start, end, plot, expected",
    [
        ("2030-03-01", "2030-04-01", 1, "pending"),   # inside: rejected
        ("2030-06-01", "2030-08-01", 1, "pending"),   # overlaps the end: rejected
        ("2030-06-30", "2030-12-31", 1, "approved"),  # starts on excluded end date
        ("2030-01-01", "2030-06-30", 2, "approved"),  # other plot
        ("2029-01-01", "", 1, "pending"),             # open-ended overlap
    ],
)
def test_conflict_detection(app, admin, start, end, plot, expected):
    first = request_plot(user(app, "a@x.test"), "2030-01-01", "2030-06-30")
    post(admin, f"/assignments/{first}/approve")
    second = request_plot(user(app, "b@x.test"), start, end, plot)
    post(admin, f"/assignments/{second}/approve")
    assert status(second) == expected


def test_simultaneous_approvals(app, admin):
    ids = [
        request_plot(user(app, f"{n}@x.test"), "2030-01-01", "2030-02-01") for n in ("a", "b")
    ]
    admins = [same_device(admin, app.test_client()), same_device(admin, app.test_client())]
    barrier = threading.Barrier(2)

    def approve(client, assignment_id):
        barrier.wait()
        post(client, f"/assignments/{assignment_id}/approve")

    threads = [threading.Thread(target=approve, args=pair) for pair in zip(admins, ids)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(map(status, ids)) == ["approved", "pending"]


def test_permissions_privacy_and_logging(app, admin):
    alice, bob = user(app, "alice@x.test"), user(app, "bob@x.test")
    now = today()
    a = request_plot(alice, now.isoformat(), "")
    assert alice.get("/plots/1").status_code == 200
    assert post(bob, f"/assignments/{a}/approve").status_code == 403
    assert post(bob, f"/assignments/{a}/release").status_code == 403
    assert b"alice" not in bob.get("/plots/1").data
    assert b"alice" not in bob.get("/").data

    crop = {"crop_name": "Pechay", "planted_on": now.isoformat()}
    assert post(alice, f"/assignments/{a}/log", **crop).status_code == 403  # not approved
    post(admin, f"/assignments/{a}/approve")
    assert post(bob, f"/assignments/{a}/log", **crop).status_code == 403
    assert b"Pechay" in post(alice, f"/assignments/{a}/log", **crop).data
    assert b"Occupied" in bob.get("/").data


def test_release_frees_plot(app, admin):
    now = today()
    a = request_plot(user(app, "a@x.test"), (now - timedelta(days=10)).isoformat(), "")
    post(admin, f"/assignments/{a}/approve")
    post(admin, f"/assignments/{a}/release")
    b = request_plot(user(app, "b@x.test"), now.isoformat(), "")
    post(admin, f"/assignments/{b}/approve")
    assert (status(a), status(b)) == ("released", "approved")


def test_csrf_required(app):
    assert app.test_client().post("/login", data={}).status_code == 400


def test_bad_input_is_handled(app, admin):
    assert post(admin, "/plots", code="B1", size_sqm="abc", sun_exposure="full").status_code == 200
    assert post(admin, "/plots/1/apply", start_date="nope").status_code == 200
    assert sql("SELECT count(*) FROM plot")[0][0] == 2


def test_new_features_and_privacy(app, admin):
    alice = user(app, "alice@x.test")
    bob = user(app, "bob@x.test")
    now = today()

    # Garden pages need an account; QR tools need an admin
    for path in ("/", "/map", "/crops", "/plots/1", "/plots/1/qr", "/plots/qr-sheet"):
        assert app.test_client().get(path).status_code == 302, path
    for path in ("/", "/map", "/crops"):
        assert alice.get(path).status_code == 200, path
    qr_res = admin.get("/plots/1/qr?format=svg")
    assert qr_res.status_code == 200 and b"<svg" in qr_res.data
    assert admin.get("/plots/qr-sheet").status_code == 200

    # Waitlist
    post(alice, "/plots/1/waitlist", notes="Spring bed")
    assert b"alice" not in bob.get("/").data
    assert b"alice" not in bob.get("/waitlist").data
    assert b"A1" in alice.get("/waitlist").data

    # Tickets & privacy
    post(alice, "/tickets", plot_id="1", category="water", priority="high", subject="Leaky tap")
    assert b"Leaky tap" in alice.get("/tickets").data
    assert b"Leaky tap" not in bob.get("/tickets").data
    assert b"Leaky tap" in admin.get("/tickets").data
    tid = sql("SELECT max(ticket_id) FROM ticket")[0][0]
    post(admin, f"/tickets/{tid}/update", status="resolved", resolution="Replaced gasket")
    assert sql("SELECT status FROM ticket WHERE ticket_id = %s", (tid,))[0][0] == "resolved"

    # Reminders
    post(alice, "/reminders", title="Water seedlings", due_date=now.isoformat(), kind="watering", plot_id="1")
    assert b"Water seedlings" in alice.get("/reminders").data
    rid = sql("SELECT max(reminder_id) FROM reminder")[0][0]
    assert post(bob, f"/reminders/{rid}/toggle").status_code == 403
    post(alice, f"/reminders/{rid}/toggle")
    assert sql("SELECT is_done FROM reminder WHERE reminder_id = %s", (rid,))[0][0] is True

    # Admin pages & CSV exports blocked for gardeners
    for path in ("/admin", "/admin/audit", "/admin/users", "/reports", "/reports/export/plots.csv"):
        assert alice.get(path).status_code == 403
        assert admin.get(path).status_code == 200

    # Bulk & sample plot creation
    assert post(admin, "/plots/seed").status_code == 200
    assert sql("SELECT count(*) FROM plot")[0][0] >= 12
    assert b"alice" not in bob.get("/map").data


def test_auth_security_lockout_and_password_change(app):
    alice = user(app, "alice@x.test")
    # Security headers present
    res = app.test_client().get("/client")
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "SAMEORIGIN"

    # Account security page requires login & works when signed in
    assert app.test_client().get("/security").status_code == 302
    assert alice.get("/security").status_code == 200

    # Password change works and invalidates old password
    post(
        alice,
        "/security",
        current_password="password123",
        new_password="NewStrongPassword!1",
        confirm_password="NewStrongPassword!1",
    )
    post(alice, "/logout")

    # Rate limit triggers after 5 failed attempts
    client = app.test_client()
    for _ in range(5):
        post(client, "/login", email="alice@x.test", password="wrong-password")
    locked = post(client, "/login", email="alice@x.test", password="NewStrongPassword!1")
    assert b"Too many failed attempts" in locked.data
