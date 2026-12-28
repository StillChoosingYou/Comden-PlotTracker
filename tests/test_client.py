"""The client site: shareable link, role-specific home pages, menus and actions."""
import pytest

from tests.test_app import URL, admin, app, post, same_device, sql, user  # noqa: F401

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


def test_visitor_link_offers_registration_and_lands_on_my_garden(app, admin):
    visitor = app.test_client()
    page = visitor.get("/client").data
    assert b"Create account" in page and b"/register?next=/client" in page
    res = post(visitor, "/register", full_name="Ana Cruz", email="ana@x.test",
               password="password123", next="/client")
    assert res.request.path == "/client" and b"Hello, Ana" in res.data


def test_each_role_lands_on_its_own_home(app, admin):
    user(app, "alice@x.test")
    for email, home in (("admin@x.test", "/admin"), ("alice@x.test", "/client")):
        client = app.test_client()
        if email.startswith("admin"):
            same_device(admin, client)
            client.delete_cookie("session")
        res = post(client, "/login", email=email, password="password123", next="/")
        assert res.request.path == home


def test_menus_differ_by_role(app, admin):
    alice = user(app, "alice@x.test")
    mine, theirs = alice.get("/client").data, admin.get("/admin").data
    assert b"My Garden" in mine and b"Client link" not in mine and b"Reports" not in mine
    assert b"Client link" in theirs and b"My Garden" not in theirs


def test_only_admin_sees_the_link_page(app, admin):
    alice = user(app, "alice@x.test")
    assert alice.get("/admin/client-link").status_code == 403
    page = admin.get("/admin/client-link").data
    assert b"http://localhost/client" in page and b"<svg" in page


def test_admin_cannot_request_or_queue(app, admin):
    post(admin, "/plots/1/apply", start_date="2030-01-01")
    post(admin, "/plots/1/waitlist")
    assert sql("SELECT count(*) FROM assignment")[0][0] == 0
    assert sql("SELECT count(*) FROM waitlist")[0][0] == 0
    assert b"Request this plot" not in admin.get("/plots/1").data
    assert b"Request this plot" in user(app, "alice@x.test").get("/plots/1").data
