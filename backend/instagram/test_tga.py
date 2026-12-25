"""The firm's own Telegram account in Marketing → Messages (tga.py): what Hermes' support bridge hands over is kept as a
conversation, the page's switch and test mode decide whether the AI answers, and staff's replies wait in the outbox."""

import json
import time
from datetime import timedelta
from typing import Any, Dict
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from marketing import guide
from marketing.tests import keep_brand

from .models import Contact, Message, SellerState

KEY = "k" * 64


def said(mid: int = 1, text: str = "Salom", uid: int = 7001, **more: Any) -> Dict[str, Any]:
    return {"telegram_id": uid, "message_id": mid, "date": 1_797_000_000 + mid, "text": text, "kind": "text",
            "username": "nodira_m", "first_name": "Nodira", "last_name": "M", **more}


@override_settings(HERMES_KEY=KEY)
class TelegramAccountTests(TestCase):
    def setUp(self) -> None:
        keep_brand("orient")
        self.staff = Client()
        self.staff.force_login(get_user_model().objects.create_user("owner", is_staff=True))
        self.bridge = Client()

    def call(self, action: str, body: Dict[str, Any], key: str = KEY):
        return self.bridge.post(f"/api/hermes/tga/{action}", json.dumps(body), content_type="application/json",
                                HTTP_AUTHORIZATION=f"Bearer {key}")

    def begin(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """The message kept, then a worker beginning with that person."""
        self.call("message", body)
        return self.call("begin", {"telegram_id": body["telegram_id"]}).json()

    def outbox(self, key: str = KEY, **account: str):
        return self.bridge.get("/api/hermes/tga/outbox", account, HTTP_AUTHORIZATION=f"Bearer {key}")

    def desk(self, path: str, body: Dict[str, Any] = None):
        if body is None:
            return self.staff.get(f"/api/seller/{path}")
        return self.staff.post(f"/api/seller/{path}", body, content_type="application/json")

    def customer(self) -> Contact:
        return Contact.objects.get(igsid="tga:7001")

    # ------------------------------------------------------------- the bridge's calls

    def test_only_with_the_hermes_key(self) -> None:
        self.assertEqual(self.call("message", said(), key="wrong").status_code, 403)
        self.assertEqual(self.outbox(key="wrong").status_code, 403)
        with override_settings(HERMES_KEY=""):
            self.assertEqual(self.call("message", said(), key="").status_code, 404)
        self.assertFalse(Contact.objects.exists())

    def test_a_message_is_kept_once_as_a_telegram_customer(self) -> None:
        self.assertEqual(self.call("message", said()).json(), {"ok": True, "kept": True})
        self.call("message", said())                                  # handed over twice
        c = self.customer()
        self.assertEqual((c.channel, c.username, c.name), ("tga", "nodira_m", "Nodira M"))
        self.assertEqual(c.messages.count(), 1)
        m = c.messages.get()
        self.assertEqual((m.direction, m.text, m.mid, m.account_id), ("in", "Salom", "tga:7001:1", "tga"))
        self.assertIsNotNone(c.last_inbound_at)

    def test_the_switch_decides_whether_the_ai_answers(self) -> None:
        self.call("message", said())
        r = self.desk("ai", {"channel": "tga", "on": True}).json()
        self.assertFalse(r["ai"]["tga"]["off"])
        self.assertTrue(self.begin(said(2))["ai"])
        self.assertTrue(SellerState.objects.get().tga_on)
        self.assertFalse(SellerState.objects.get().ig_on)             # Instagram's switch is its own
        self.desk("ai", {"channel": "tga", "on": False})
        self.assertFalse(self.begin(said(3))["ai"])

    def test_the_ai_is_given_the_guide_as_it_is_now(self) -> None:
        for text in ("# 1. Birinchi\n\nSotma.", "# 2. Ikkinchi\n\nQisqa yoz."):
            guide.save({"name": "", "text": text}, "uz")
        self.assertNotIn("guide", self.begin(said()))       # nobody answers: no rules handed over
        self.desk("ai", {"channel": "tga", "on": True})
        self.assertEqual(self.begin(said(2))["guide"],
                         "# 1. Birinchi\n\nSotma.\n\n# 2. Ikkinchi\n\nQisqa yoz.")
        first = guide.page()["sections"][0]["name"]
        guide.switch({"name": first, "on": False}, "uz")
        self.assertEqual(self.begin(said(3))["guide"], "# 2. Ikkinchi\n\nQisqa yoz.")
        with mock.patch.object(guide, "MAX_CHARS", 5):
            self.assertEqual(self.begin(said(4))["guide"], "")

    def test_test_mode_answers_only_telegram_testers(self) -> None:
        self.desk("ai", {"channel": "tga", "on": True})
        r = self.desk("testing", {"on": True}).json()
        self.assertTrue(r["ai"]["tga"]["off"])                        # test mode switches every channel off
        self.assertFalse(self.begin(said())["ai"])
        self.assertEqual(self.desk("testers", {"scope": "telegram", "who": "@Nodira_M"}).status_code, 200)
        self.assertTrue(self.begin(said(2))["ai"])
        self.assertFalse(self.begin(said(3, uid=8002, username="other"))["ai"])
        self.desk("testers", {"scope": "telegram", "who": "8002"})   # by Telegram id
        self.assertTrue(self.begin(said(4, uid=8002, username="other"))["ai"])
        self.desk("testers", {"scope": "instagram", "who": "8003"})  # an Instagram tester is not a Telegram one
        self.assertFalse(self.begin(said(5, uid=8003, username=""))["ai"])

    def test_the_ai_answer_and_the_staff_app_message_are_kept_as_theirs(self) -> None:
        self.call("message", said(text="Narxi qancha?"))
        self.assertTrue(self.call("answer", {"telegram_id": 7001, "message_id": 2, "text": "Advokat aytadi.",
                                              "model": "gemini"}).json()["kept"])
        self.assertTrue(self.call("staff", {"telegram_id": 7001, "message_id": 3, "text": "Men qo'ng'iroq qilaman"}).json()["kept"])
        self.assertFalse(self.call("staff", {"telegram_id": 7001, "message_id": 3, "text": "x"}).json()["kept"])
        page = self.desk(f"conversations/{self.customer().pk}").json()
        self.assertEqual([(m["dir"], m["author"], m["text"]) for m in page["messages"]],
                         [("in", "customer", "Narxi qancha?"), ("out", "bot", "Advokat aytadi."),
                          ("out", "staff_app", "Men qo'ng'iroq qilaman")])
        self.assertEqual(page["customer"]["channel"], "tga")
        self.assertEqual(page["customer"]["ref"], "7001")
        self.assertTrue(page["customer"]["window_open"])              # Telegram has no 24-hour window

    def test_staff_write_there_the_ai_waits_half_an_hour_and_then_reads_it(self) -> None:
        self.desk("ai", {"channel": "tga", "on": True})
        now = int(time.time())
        self.call("message", said(1, "Salom", date=now - 3000))
        self.call("staff", {"telegram_id": 7001, "message_id": 2, "date": now - 600, "text": "Hujjatlarni tashlang"})
        self.call("message", said(3, "Mana", date=now - 300))
        got = self.call("begin", {"telegram_id": 7001, "ids": [3]}).json()
        self.assertEqual((got["ai"], got["staff_at"], "missed" in got), (True, now - 600, False))
        self.assertAlmostEqual(got["wait"], 1500, delta=3)             # it came inside the pause: 30 minutes of its own
        self.assertAlmostEqual(self.call("begin", {"telegram_id": 7001, "check": True}).json()["wait"], 1500, delta=3)
        self.assertIsNone(self.customer().messages.get(text="Mana").raw.get("ai"))    # nobody is writing yet
        page = self.desk(f"conversations/{self.customer().pk}").json()["customer"]
        self.assertEqual((page["paused"], page["taken_by"]), (True, None))
        self.assertAlmostEqual(page["paused_until"], (now + 1500) * 1000, delta=3000)
        Message.objects.filter(text="Hujjatlarni tashlang").update(sent_at=timezone.now() - timedelta(minutes=45))
        Message.objects.filter(text="Mana").update(sent_at=timezone.now() - timedelta(minutes=31))
        got = self.call("begin", {"telegram_id": 7001, "ids": [3]}).json()
        self.assertNotIn("wait", got)                                   # staff did not answer it: the AI does
        self.assertEqual([(x["who"], x["text"]) for x in got["missed"]], [("customer", "Salom"), ("staff", "Hujjatlarni tashlang")])
        self.assertIsNotNone(self.customer().messages.get(text="Mana").raw.get("ai"))
        self.call("answer", {"telegram_id": 7001, "message_id": 4, "text": "Rahmat, qabul qildim."})
        self.call("message", said(5, "Yana bitta savol", date=now))
        got = self.call("begin", {"telegram_id": 7001, "ids": [5]}).json()
        self.assertEqual((got.get("wait"), got["missed"]), (None, []))    # it has seen all of it
        whole = self.call("begin", {"telegram_id": 7001, "ids": [5], "fresh": True}).json()["missed"]
        self.assertEqual([x["who"] for x in whole], ["customer", "staff", "customer", "seller"])

    # ------------------------------------------------------------- the page

    def test_the_page_lists_the_account_once_the_bridge_is_alive(self) -> None:
        self.assertEqual(self.desk("overview").json()["health"]["telegram_account"]["state"], "off")
        self.outbox(id="1000000001", name="Orient rent", username="orientrent")
        ov = self.desk("overview").json()
        self.assertEqual(ov["health"]["telegram_account"], {"state": "ok", "code": "tga_ok", "account": "orientrent"})
        self.call("message", said())
        self.assertEqual(ov["waiting"].get("tga"), 0)
        self.assertEqual(self.desk("overview").json()["waiting"]["tga"], 1)
        listed = self.desk("conversations").json()
        self.assertEqual([i["channel"] for i in listed["items"]], ["tga"])
        self.assertIn({"key": "tga", "channel": "tga", "brand": "Orient rent", "username": "orientrent"}, listed["accounts"])

    def test_the_bridges_guard_shows_on_the_page_and_clears(self) -> None:
        import time

        until = int(time.time()) + 600
        self.outbox(username="orientrent", limited_reason="Telegram 30 soniya kutishni so'radi (FloodWait)",
                    limited_until=str(until))
        h = self.desk("overview").json()["health"]["telegram_account"]
        self.assertEqual((h["state"], h["code"]), ("warn", "tga_limited"))
        self.assertIn("FloodWait", h["detail"])
        self.outbox(username="orientrent")                                   # the rest is over: the bridge says nothing
        self.assertEqual(self.desk("overview").json()["health"]["telegram_account"]["state"], "ok")

    def test_staff_reply_waits_in_the_outbox_and_is_marked_sent(self) -> None:
        self.call("message", said())
        c = self.customer()
        self.assertEqual(self.desk(f"conversations/{c.pk}/send", {"text": "Salom!"}).json()["code"], "tga_unreachable")
        self.outbox(username="orientrent")
        self.assertEqual(self.desk(f"conversations/{c.pk}/send", {"text": "Salom!"}).json(), {"ok": True})
        items = self.outbox(username="orientrent").json()["items"]
        self.assertEqual([(i["telegram_id"], i["text"]) for i in items], [(7001, "Salom!")])
        self.assertEqual(self.outbox().json()["items"], [])              # handed out once
        self.assertEqual(self.outbox().json()["wait"], 5)                # the page's wait before an answer
        self.assertTrue(self.call("sent", {"id": items[0]["id"], "message_id": 5}).json()["kept"])
        m = Message.objects.get(pk=items[0]["id"])
        self.assertEqual((m.mid, m.raw["outbox"], m.raw["panel"]), ("tga:7001:5", "sent", "owner"))
        page = self.desk(f"conversations/{c.pk}").json()
        self.assertEqual(page["messages"][-1]["author"], "staff")

    def test_a_refused_reply_shows_telegrams_words(self) -> None:
        self.call("message", said())
        self.outbox()
        self.desk(f"conversations/{self.customer().pk}/send", {"text": "Salom!"})
        item = self.outbox().json()["items"][0]
        self.call("sent", {"id": item["id"], "error": "PeerFlood"})
        m = Message.objects.get(pk=item["id"])
        self.assertEqual((m.error, m.raw["outbox"]), ("PeerFlood", "failed"))

    def test_files_from_the_page_are_not_sent_to_telegram_yet(self) -> None:
        self.call("message", said())
        r = self.staff.post(f"/api/seller/conversations/{self.customer().pk}/file?name=a.png", b"x",
                            content_type="application/octet-stream")
        self.assertEqual((r.status_code, r.json()["code"]), (409, "tga_file"))
