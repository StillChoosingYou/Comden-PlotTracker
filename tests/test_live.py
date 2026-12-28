"""Real-time updates: the version changes with visible data, and only then."""
import pytest

from tests.test_app import URL, admin, app, post, user  # noqa: F401

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


def version(client):
    return client.get("/live/version").get_json()["version"]


def test_page_carries_the_current_version(app, admin):
    visitor = app.test_client()
    assert f'data-live="{version(visitor)}"'.encode() in visitor.get("/client").data


def test_a_plot_request_updates_other_viewers(app, admin):
    alice = user(app, "alice@x.test")
    visitor = app.test_client()
    before = version(visitor), version(admin)
    post(alice, "/plots/1/apply", start_date="2030-01-01")
    assert version(visitor) != before[0] and version(admin) != before[1]


def test_logins_and_other_peoples_reminders_do_not_refresh_pages(app, admin):
    alice = user(app, "alice@x.test")
    bob = user(app, "bob@x.test")
    before = version(bob), version(alice)
    post(app.test_client(), "/login", email="bob@x.test", password="password123")
    post(alice, "/reminders", title="Water", due_date="2030-01-01")
    assert version(bob) == before[0] and version(alice) != before[1]


def test_polling_does_not_extend_a_login(app, admin):
    with admin.session_transaction() as s:
        s.permanent = True
    assert "Set-Cookie" not in admin.get("/live/version").headers
    assert "Set-Cookie" in admin.get("/admin").headers
