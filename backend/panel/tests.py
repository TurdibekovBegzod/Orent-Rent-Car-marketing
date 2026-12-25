import json
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from . import views

PAGES = {"login.html": "<!doctype html><title>login</title>", "monitor.html": "<!doctype html><title>panel</title>"}


def fake_read_text(self, encoding=None):
    try:
        return PAGES[Path(self).name]
    except KeyError:
        raise FileNotFoundError(self) from None


@mock.patch.object(Path, "read_text", fake_read_text)
class PanelTests(TestCase):
    password = "Very-long-test-pass-42"

    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user("malika", "malika@example.com", self.password, is_staff=True)
        self.plain = User.objects.create_user("guest", "guest@example.com", self.password)
        self.client = Client(enforce_csrf_checks=True)

    def csrf(self) -> str:
        state = self.client.get("/api/auth/state").json()
        return state["csrf"]

    def post(self, path, body, token=None):
        return self.client.post(path, json.dumps(body), content_type="application/json",
                                HTTP_X_CSRF_TOKEN=token if token is not None else self.csrf())

    def test_panel_needs_sign_in(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].startswith("/login/?next="))

    def test_old_panel_links_move_to_the_home_page(self):
        r = self.client.get("/panel/")
        self.assertEqual((r.status_code, r["Location"]), (301, "/"))
        r = self.client.get("/panel/login/?next=/")
        self.assertEqual((r.status_code, r["Location"]), (301, "/login/?next=/"))

    def test_login_page_is_served_with_csp(self):
        r = self.client.get("/login/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("login", r.content.decode())
        self.assertIn("script-src 'self'", r["Content-Security-Policy"])

    def test_state_before_sign_in(self):
        state = self.client.get("/api/auth/state").json()
        self.assertFalse(state["signed_in"])
        self.assertTrue(state["accounts"])
        self.assertTrue(state["csrf"])

    def test_login_without_csrf_is_refused(self):
        r = self.post("/api/auth/login", {"login": "malika", "password": self.password}, token="")
        self.assertEqual(r.status_code, 403)

    def test_wrong_password(self):
        r = self.post("/api/auth/login", {"login": "malika", "password": "nope"})
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["code"], "auth.wrong")

    def test_non_staff_cannot_sign_in(self):
        r = self.post("/api/auth/login", {"login": "guest", "password": self.password})
        self.assertEqual(r.status_code, 401)

    def test_login_by_email_opens_the_panel(self):
        r = self.post("/api/auth/login", {"login": "MALIKA@example.com", "password": self.password})
        self.assertEqual(r.status_code, 200)
        me = r.json()
        self.assertEqual(r["Clear-Site-Data"], '"cache"')      # no old copy of the home page after signing in
        self.assertEqual(me["username"], "malika")
        self.assertIn("marketing.view", me["permissions"])
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("panel", page.content.decode())
        self.assertEqual(self.client.get("/api/auth/me").json()["username"], "malika")

    def test_me_needs_sign_in(self):
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_signed_in_non_staff_is_denied(self):
        self.client.force_login(self.plain)
        r = self.client.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("denied=", r["Location"])

    def test_logout(self):
        self.client.force_login(self.staff)
        token = self.client.get("/api/auth/me").json()["csrf"]
        self.assertEqual(self.post("/api/auth/logout", {}, token=token).status_code, 200)
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_change_password(self):
        self.client.force_login(self.staff)
        token = self.client.get("/api/auth/me").json()["csrf"]
        bad = self.post("/api/auth/password", {"current": "wrong", "new": "Another-long-pass-77"}, token=token)
        self.assertEqual(bad.status_code, 400)
        weak = self.post("/api/auth/password", {"current": self.password, "new": "123"}, token=token)
        self.assertEqual(weak.status_code, 400)
        ok = self.post("/api/auth/password", {"current": self.password, "new": "Another-long-pass-77"}, token=token)
        self.assertEqual(ok.status_code, 200)
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password("Another-long-pass-77"))
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)     # still signed in

    def test_missing_build_is_503(self):
        with mock.patch.dict(PAGES, {}, clear=True):
            self.assertEqual(self.client.get("/login/").status_code, 503)

    def test_permissions_list_is_what_the_pages_check(self):
        self.assertEqual(set(views.PANEL_PERMISSIONS), {
            "marketing.view", "seller.view", "seller.answer", "seller.manage", "settings.manage", "people.manage"})

    def test_session_ends_30_minutes_after_sign_in_however_busy(self):
        from datetime import timedelta

        from django.utils import timezone

        start = timezone.now()
        with mock.patch("django.utils.timezone.now", return_value=start):
            self.assertEqual(self.post("/api/auth/login", {"login": "malika", "password": self.password}).status_code, 200)
            me = self.client.get("/api/auth/me").json()
        self.assertTrue(1790 <= me["session_left"] <= 1800)
        with mock.patch("django.utils.timezone.now", return_value=start + timedelta(minutes=20)):
            token = self.client.get("/api/auth/me").json()["csrf"]
            # busy at 20 minutes, even saving the session again (a new password rotates it): the end does not move
            self.assertEqual(self.post("/api/auth/password", {"current": self.password, "new": "Another-long-pass-77"},
                                       token=token).status_code, 200)
            self.assertTrue(590 <= self.client.get("/api/auth/me").json()["session_left"] <= 600)
            self.assertEqual(self.client.get("/").status_code, 200)
        with mock.patch("django.utils.timezone.now", return_value=start + timedelta(minutes=31)):
            self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
            r = self.client.get("/")
            self.assertEqual(r.status_code, 302)
            self.assertTrue(r["Location"].startswith("/login/?next="))
