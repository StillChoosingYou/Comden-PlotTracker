"""Regression tests grouped by ISO/IEC 25010 quality characteristic."""
from datetime import timedelta

import pytest

from app.plots import today
from tests.test_app import URL, admin, app, post, request_plot, sql, status, user  # noqa: F401

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


# ---- Functional correctness ----

def test_map_shows_every_plot_even_when_positions_collide(admin):
    post(admin, "/plots/seed")
    post(admin, "/plots/bulk", prefix="Z", start_num="1", count="4", size_sqm="5",
         sun_exposure="full", zone="Zone Z")  # defaults to row 0, already taken
    page = admin.get("/map").data.decode()
    for code, in sql("SELECT code FROM plot"):
        assert f">{code}<" in page, code


def _growing_log(app, admin):
    alice = user(app, "alice@x.test")
    a = request_plot(alice, (today() - timedelta(days=5)).isoformat(), "")
    post(admin, f"/assignments/{a}/approve")
    post(alice, f"/assignments/{a}/log", crop_name="Okra", planted_on=today().isoformat())
    return alice, sql("SELECT max(log_id) FROM planting_log")[0][0]


@pytest.mark.parametrize("fields", [
    {"harvested_on": "2001-01-01"},          # before planting
    {"harvested_on": "2999-01-01"},          # in the future
    {"yield_kg": "Infinity"},
    {"yield_kg": "NaN"},
    {"yield_kg": "1000000"},
])
def test_impossible_harvest_is_refused(app, admin, fields):
    alice, log_id = _growing_log(app, admin)
    res = post(alice, f"/logs/{log_id}/update", status="harvested", **fields)
    assert res.status_code == 200
    assert sql("SELECT status FROM planting_log")[0][0] == "growing"


# ---- Reliability: bad input never causes a server error ----

@pytest.mark.parametrize("path, data", [
    ("/reminders", {"title": "x", "due_date": "2030-01-01", "plot_id": "999"}),
    ("/tickets", {"subject": "x", "plot_id": "\u00b2"}),
    ("/tickets", {"subject": "a\x00b"}),
    ("/plots/bulk", {"prefix": "Q", "count": "2", "size_sqm": "5",
                     "sun_exposure": "full", "row_pos": "99999999999"}),
    ("/plots", {"code": "N1", "size_sqm": "NaN", "sun_exposure": "full"}),
])
def test_bad_input_is_not_a_server_error(app, admin, path, data):
    app.config["PROPAGATE_EXCEPTIONS"] = False
    assert post(admin, path, **data).status_code < 500
    assert not sql("SELECT 1 FROM plot WHERE code = 'N1'")


def test_map_save_rejects_non_object(app, admin):
    with admin.session_transaction() as s:
        s["csrf_token"] = "t"
    res = admin.post("/map/positions", json=[1], headers={"X-CSRF-Token": "t"})
    assert res.status_code == 400


def test_health_check(app):
    assert app.test_client().get("/health").get_json() == {"status": "ok"}


def test_database_outage_shows_friendly_page(app):
    app.config.update(DATABASE_URL="postgresql://x@127.0.0.1:1/x", PROPAGATE_EXCEPTIONS=False)
    res = app.test_client().get("/client")
    assert res.status_code == 503 and b"temporarily unavailable" in res.data


# ---- Security ----

def test_password_change_signs_out_other_devices(app):
    phone = user(app, "alice@x.test")
    laptop = app.test_client()
    post(laptop, "/login", email="alice@x.test", password="password123")
    assert laptop.get("/security").status_code == 200
    post(phone, "/security", current_password="password123",
         new_password="Another-pass-1", confirm_password="Another-pass-1")
    assert phone.get("/security").status_code == 200
    assert laptop.get("/security").status_code == 302


@pytest.mark.parametrize("target", ["https://evil.test", "//evil.test", "/\\evil.test"])
def test_no_open_redirect(app, admin, target):
    a = request_plot(user(app, "a@x.test"), "2030-01-01", "2030-02-01")
    with admin.session_transaction() as s:
        s["csrf_token"] = "t"
    res = admin.post(f"/assignments/{a}/approve", data={"csrf_token": "t", "next": target})
    assert "evil" not in res.headers["Location"]
    res = admin.post("/tickets", data={"csrf_token": "t", "subject": "x", "next": target})
    assert "evil" not in res.headers["Location"]


# ---- Functional appropriateness: waitlist follow-through ----

def test_waitlist_notify_and_fulfil(app, admin):
    bob = user(app, "bob@x.test")
    post(bob, "/plots/1/waitlist")
    wid = sql("SELECT max(waitlist_id) FROM waitlist")[0][0]
    post(admin, f"/waitlist/{wid}/status", status="notified")
    post(admin, f"/waitlist/{wid}/status", status="notified")  # no duplicate
    assert b"Plot A1 is open" in bob.get("/reminders").data
    assert sql("SELECT count(*) FROM reminder")[0][0] == 1
    a = request_plot(bob, today().isoformat(), "")
    post(admin, f"/assignments/{a}/approve")
    assert status(a) == "approved"
    assert sql("SELECT status FROM waitlist")[0][0] == "fulfilled"


# ---- Interaction capability, compatibility, installability ----

def test_help_skip_link_manifest_and_excel_csv(app, admin):
    anon = app.test_client()
    assert b"How it works" in anon.get("/help").data
    home = anon.get("/client").data
    assert b'href="#main"' in home and b"manifest.webmanifest" in home
    manifest = anon.get("/static/manifest.webmanifest")
    assert manifest.status_code == 200 and b"icon-512.png" in manifest.data
    assert admin.get("/reports/export/plots.csv").data.startswith(b"\xef\xbb\xbf")
