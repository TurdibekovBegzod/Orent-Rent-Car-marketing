"""Marketing → Messages (desk.py): the Direct the webhook kept, and a reply sent through a fake Meta."""

from datetime import timedelta
from typing import Any, Dict, List
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone

from marketing import graph
from marketing.graph import MetaError
from marketing.meta_app import store
from marketing.tests import ORIENT, MAIN_TOKEN, PAGE_TOKEN, keep_brand

from .models import Contact, Message


class DeskTests(TestCase):
    def setUp(self) -> None:
        keep_brand("orient")
        store({"META_APP_SECRET": "app-secret", "META_VERIFY_TOKEN": "verify"})
        self.user = get_user_model().objects.create_user("owner", password="Long-test-pass-42", is_staff=True)
        self.client = Client()
        self.client.force_login(self.user)
        now = timezone.now()
        self.c = Contact.objects.create(igsid="555", username="ali", source_ad_id="77",
                                        source_referral={"ad_id": "77", "ads_context_data": {"ad_title": "Aliment"}},
                                        last_message_at=now - timedelta(minutes=5),
                                        last_inbound_at=now - timedelta(minutes=5))
        Message.objects.create(contact=self.c, account_id=ORIENT["ig_user_id"], mid="m1", direction="out",
                               text="Assalomu alaykum", sent_at=now - timedelta(minutes=20))
        Message.objects.create(contact=self.c, account_id=ORIENT["ig_user_id"], mid="m2", direction="in",
                               text="Aliment qancha?", sent_at=now - timedelta(minutes=5),
                               attachments=[{"type": "image", "payload": {"url": "https://lookaside.fbsbx.com/x"}}])

    def test_staff_only(self) -> None:
        self.assertEqual(Client().get("/api/seller/overview").status_code, 401)

    def test_overview_counts_who_waits(self) -> None:
        r = self.client.get("/api/seller/overview").json()
        self.assertEqual(r["waiting"], {"ig": 1, "tga": 0})
        self.assertEqual((r["company"], r["health"]["instagram"]["state"]), ("Orient Rent", "warn"))   # no webhook yet
        self.assertTrue(all(a["off"] for a in r["ai"].values()))

    def test_the_list_and_a_conversation_are_the_real_ones(self) -> None:
        r = self.client.get("/api/seller/conversations").json()
        self.assertEqual(len(r["items"]), 1)
        item = r["items"][0]
        self.assertEqual((item["brand"], item["name"], item["handle"], item["last_text"], item["source"]),
                         ("Orient Rent", "@ali", "", "Aliment qancha?", "ad:77 · Aliment"))   # no name: @username is it
        self.assertIsNotNone(item["waiting_since"])
        self.assertEqual(r["accounts"], [{"key": "ig:Orient Rent", "channel": "ig", "brand": "Orient Rent",
                                          "username": "orientrentcar"}])
        self.assertEqual(self.client.get("/api/seller/conversations", {"q": "zzz"}).json()["items"], [])
        conv = self.client.get(f"/api/seller/conversations/{self.c.pk}").json()
        self.assertEqual([m["author"] for m in conv["messages"]], ["staff_app", "customer"])
        self.assertEqual(conv["messages"][1]["media"], [{"kind": "photo", "name": ""}])
        self.assertTrue(conv["customer"]["window_open"])

    def test_who_the_customer_is_asked_of_meta(self) -> None:
        from . import desk, views

        c = Contact.objects.create(igsid="777", last_message_at=timezone.now(), last_inbound_at=timezone.now())
        Message.objects.create(contact=c, account_id=ORIENT["ig_user_id"], mid="m9", direction="in", text="Salom",
                               sent_at=timezone.now())
        calls: List[Dict[str, Any]] = []

        def meta(method, path, token, env, **p):
            calls.append({"path": path, "token": token, **p})
            if path == ORIENT["page_id"]:
                return {"access_token": PAGE_TOKEN}
            return {"username": "vali_v", "name": "Vali Valiyev", "id": "777"}

        inline = mock.patch.object(desk, "fill_later", lambda pks: [desk.fill_profile(pk) for pk in pks])
        with inline, mock.patch.object(graph, "call", meta):
            item = next(i for i in self.client.get("/api/seller/conversations").json()["items"] if i["id"] == c.pk)
            self.assertEqual((item["name"], item["handle"]), ("", ""))          # this answer did not wait for Meta
            item = next(i for i in self.client.get("/api/seller/conversations").json()["items"] if i["id"] == c.pk)
            self.assertEqual((item["name"], item["handle"]), ("Vali Valiyev", "@vali_v"))
            self.assertEqual(calls[-1], {"path": "777", "token": PAGE_TOKEN, "fields": "name,username"})
            n = len(calls)
            self.client.get("/api/seller/conversations")
            self.assertEqual(len(calls), n)                                     # known now: Meta is not asked again
            conv = self.client.get(f"/api/seller/conversations/{c.pk}").json()["customer"]
            self.assertEqual((conv["name"], conv["handle"], conv["username"]), ("Vali Valiyev", "@vali_v", "vali_v"))

    def test_a_refused_profile_is_not_asked_again_at_once(self) -> None:
        from . import desk

        c = Contact.objects.create(igsid="778", last_message_at=timezone.now())
        Message.objects.create(contact=c, account_id=ORIENT["ig_user_id"], mid="m8", direction="in", text="Hi",
                               sent_at=timezone.now())
        with mock.patch.object(graph, "call", side_effect=MetaError("(#230) Requires pages_messaging")) as meta:
            self.assertFalse(desk.fill_profile(c.pk))
            self.assertFalse(desk.fill_profile(c.pk))
        self.assertEqual(meta.call_count, 1)
        c.refresh_from_db()
        self.assertEqual((c.username, c.name), ("", ""))
        self.assertIsNotNone(c.profile_at)

    def test_the_webhook_asks_for_a_new_writer(self) -> None:
        from . import views

        new = Contact.objects.create(igsid="901")
        asked: List[int] = []
        payload = {"entry": [{"id": ORIENT["ig_user_id"], "messaging": [
            {"sender": {"id": "901"}, "recipient": {"id": ORIENT["ig_user_id"]}, "message": {"mid": "x", "text": "hi"}},
            {"sender": {"id": ORIENT["ig_user_id"]}, "recipient": {"id": "555"}, "message": {"mid": "y", "is_echo": True}},
        ]}]}
        with mock.patch("instagram.desk.fill_later", lambda pks: asked.extend(pks)):
            views._profiles(payload)
        self.assertEqual(asked, [new.pk])                    # 555 (ali) already has a @username

    def test_a_picture_opens_at_instagrams_address(self) -> None:
        m = Message.objects.get(mid="m2")
        r = self.client.get(f"/api/seller/media/{m.pk}/0")
        self.assertEqual((r.status_code, r["Location"]), (302, "https://lookaside.fbsbx.com/x"))
        self.assertEqual(self.client.get(f"/api/seller/media/{m.pk}/1").status_code, 404)

    def test_a_reply_goes_through_the_brands_page(self) -> None:
        calls: List[Dict[str, Any]] = []

        def meta(method, path, token, env, **p):
            calls.append({"method": method, "path": path, "token": token, **p})
            if method == "GET":
                return {"access_token": PAGE_TOKEN, "id": ORIENT["page_id"]}
            return {"recipient_id": "555", "message_id": "m3"}

        with mock.patch.object(graph, "call", meta):
            r = self.client.post(f"/api/seller/conversations/{self.c.pk}/send", {"text": "Bepul konsultatsiya bor"},
                                 content_type="application/json")
        self.assertEqual(r.json(), {"ok": True})
        self.assertEqual([(c["method"], c["path"], c["token"]) for c in calls],
                         [("GET", ORIENT["page_id"], MAIN_TOKEN), ("POST", f"{ORIENT['page_id']}/messages", PAGE_TOKEN)])
        self.assertEqual((calls[1]["recipient"], calls[1]["message"]), ({"id": "555"}, {"text": "Bepul konsultatsiya bor"}))
        sent = Message.objects.get(mid="m3")
        self.assertEqual((sent.direction, sent.raw), ("out", {"panel": "owner"}))
        conv = self.client.get(f"/api/seller/conversations/{self.c.pk}").json()
        self.assertEqual((conv["messages"][-1]["author"], conv["messages"][-1]["staff"]), ("staff", "owner"))

    def test_no_reply_after_instagrams_24_hours(self) -> None:
        Contact.objects.filter(pk=self.c.pk).update(last_inbound_at=timezone.now() - timedelta(hours=25))
        with mock.patch.object(graph, "call") as meta:
            r = self.client.post(f"/api/seller/conversations/{self.c.pk}/send", {"text": "Salom"},
                                 content_type="application/json")
        meta.assert_not_called()
        self.assertEqual((r.json()["ok"], r.json()["code"]), (False, "ig_window"))

    def test_metas_refusal_is_said(self) -> None:
        with mock.patch.object(graph, "call", side_effect=MetaError("(#10) This message is sent outside of allowed window")):
            r = self.client.post(f"/api/seller/conversations/{self.c.pk}/send", {"text": "Salom"},
                                 content_type="application/json")
        self.assertEqual((r.json()["code"], r.json()["detail"]), ("ig_refused", "(#10) This message is sent outside of allowed window"))
        self.assertFalse(Message.objects.filter(text="Salom").exists())

    def test_what_is_not_on_this_server_says_so(self) -> None:
        for path in (f"conversations/{self.c.pk}/take", f"conversations/{self.c.pk}/stage"):
            r = self.client.post(f"/api/seller/{path}", {}, content_type="application/json")
            self.assertEqual((r.status_code, r.json()["code"]), (409, "not_here"), path)
        self.assertEqual(self.client.get("/api/seller/orders", {"kind": "lead"}).json()["items"], [])
