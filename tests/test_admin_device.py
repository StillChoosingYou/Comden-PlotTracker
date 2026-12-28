"""One trusted admin device: PIN and CAPTCHA to move it."""
from unittest import mock

import pytest

from tests.test_app import URL, admin, admin_login, app, post, same_device, sql, user  # noqa: F401

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


def log_in(client, email="admin@x.test"):
    return post(client, "/login", email=email, password="password123")


def verify(client, pin="482915", captcha="13579"):
    with mock.patch("app.admin_gate.random_code", return_value="13579"):
        client.get("/admin/verify")
        return post(client, "/admin/verify", pin=pin, captcha=captcha)


def test_trusted_device_needs_only_the_password(app, admin):
    post(admin, "/logout")
    assert log_in(admin).request.path == "/admin"


def test_another_device_needs_pin_and_captcha_and_takes_over(app, admin):
    other = app.test_client()
    assert log_in(other).request.path == "/admin/verify"
    assert other.get("/admin").status_code == 302  # password alone is not enough
    assert verify(other, captcha="00000").request.path == "/admin/verify"
    assert verify(other, pin="000001").request.path == "/admin/verify"
    assert admin.get("/admin").status_code == 200  # still the trusted one
    assert verify(other).request.path == "/admin"
    assert admin.get("/admin").status_code == 302  # the old device is out
    assert other.get("/admin").status_code == 200


def test_pin_guessing_locks(app, admin):
    other = app.test_client()
    log_in(other)
    for _ in range(5):
        verify(other, pin="000001")
    assert b"Too many failed attempts" in verify(other).data
    assert other.get("/admin").status_code == 302


def test_captcha_cannot_be_reused_or_read(app, admin):
    other = app.test_client()
    log_in(other)
    with mock.patch("app.admin_gate.random_code", return_value="13579"):
        page = other.get("/admin/verify").data
    assert b"13579" not in page and b"<svg" in page
    with other.session_transaction() as s:
        assert s["captcha"] != "13579"


def test_weak_first_pin_is_refused(app):
    client = user(app, "boss@x.test")
    post(client, "/logout")
    sql("UPDATE users SET role = 'admin'")
    assert admin_login(client, "boss@x.test", pin="111111").request.path == "/admin/verify"
    assert sql("SELECT admin_pin_hash FROM users")[0][0] is None


def test_stolen_session_cookie_alone_is_useless(app, admin):
    thief = app.test_client()
    thief.set_cookie("session", admin.get_cookie("session").value)
    assert thief.get("/admin").status_code == 302


def test_gardeners_can_use_many_devices(app, admin):
    phone = user(app, "ana@x.test")
    laptop = app.test_client()
    assert log_in(laptop, "ana@x.test").request.path == "/client"
    assert phone.get("/client").status_code == laptop.get("/client").status_code == 200


def test_client_link_never_opens_the_admin_panel(app, admin):
    page = admin.get("/client")
    assert page.status_code == 200 and b"Log out of admin" in page.data
