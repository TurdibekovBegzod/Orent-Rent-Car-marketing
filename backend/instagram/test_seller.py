"""Marketing → Messages → Channels and testing (seller.py): the switches, each channel's test mode and its testers."""

from typing import Any, Dict

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone

from marketing.meta_app import store
from marketing.tests import keep_brand

from . import seller
from .models import Contact


class SellerTests(TestCase):
    def setUp(self) -> None:
        keep_brand("orient")
        store({"META_APP_SECRET": "app-secret", "META_VERIFY_TOKEN": "verify"})
        self.client = Client()
        self.client.force_login(get_user_model().objects.create_user("owner", is_staff=True))
        now = timezone.now()
        self.c = Contact.objects.create(igsid="555", username="ali", last_message_at=now, last_inbound_at=now)

    def post(self, path: str, body: Dict[str, Any]):
        return self.client.post(f"/api/seller/{path}", body, content_type="application/json")

    # ---------------------------------------------------------------- whom the seller is not to answer

    def test_someone_listed_is_never_answered_by_the_seller(self) -> None:
        self.post("ai", {"channel": "ig", "on": True})
        self.post("ai", {"channel": "tga", "on": True})
        colleague = Contact.objects.create(igsid="tga:9001", channel="tga", username="Kamola_K")
        shown = lambda c: self.client.get(f"/api/seller/conversations/{c.pk}").json()["customer"]  # noqa: E731
        self.assertEqual((seller.answers()(self.c), seller.answers()(colleague), shown(colleague)["ai_skip"]), (True, True, False))
        r = self.post("skipped", {"scope": "telegram", "who": "@kamola_k"}).json()
        self.assertEqual((r["added"], [(x["scope"], x["who"]) for x in r["testing"]["skipped"]]), (True, [("telegram", "@kamola_k")]))
        self.assertFalse(self.post("skipped", {"scope": "telegram", "who": "Kamola_K"}).json()["added"])
        self.assertEqual((seller.answers()(self.c), seller.answers()(colleague)), (True, False))     # everyone else is a customer
        self.assertEqual((shown(colleague)["ai_on"], shown(colleague)["ai_skip"], shown(self.c)["ai_skip"]), (False, True, False))
        self.post("skipped", {"scope": "telegram", "who": "ali"})              # a Telegram @ali is not Instagram's
        self.assertTrue(seller.answers()(self.c))
        self.post("skipped", {"scope": "instagram", "who": "555"})             # by id as well
        self.assertFalse(seller.answers()(self.c))
        self.assertEqual(self.post("skipped", {"scope": "whatsapp", "who": "x"}).status_code, 409)
        self.assertEqual(self.post("skipped", {"scope": "telegram", "who": "no spaces"}).status_code, 400)
        self.assertEqual(self.client.get("/api/seller/overview").json()["testing"]["testers"], [])   # not testers
        for x in r["testing"]["skipped"]:
            left = self.post(f"skipped/{x['id']}/remove", {}).json()["testing"]["skipped"]
        self.assertEqual(([x["who"] for x in left], seller.answers()(colleague)), (["@ali", "555"], True))
        self.assertEqual(Client().post("/api/seller/skipped", {}, content_type="application/json").status_code, 401)

    # ---------------------------------------------------------------- switches

    def test_the_switches_are_kept(self) -> None:
        r = self.post("ai", {"channel": "ig", "on": True}).json()
        self.assertFalse(r["ai"]["ig"]["off"])
        self.assertEqual(r["ai"]["ig"]["by"], "owner")
        self.assertTrue(r["ai"]["tg"]["off"])
        self.assertEqual(self.post("ai", {"channel": "tg", "on": True}).status_code, 409)
        ov = self.client.get("/api/seller/overview").json()
        self.assertEqual((ov["ai"]["ig"]["off"], ov["live"], ov["testing"]["on"]), (False, True, False))

        r = self.post("testing", {"on": True}).json()
        self.assertTrue(r["testing"]["on"])
        self.assertTrue(r["ai"]["ig"]["off"])                       # test mode: every channel off
        self.assertEqual(self.post("ai", {"channel": "ig", "on": True}).json()["code"], "seller.testing")
        self.assertFalse(self.client.get("/api/seller/overview").json()["live"])

        r = self.post("testers", {"scope": "instagram", "who": "@Vali_V"}).json()
        self.assertEqual((r["added"], [t["who"] for t in r["testing"]["testers"]]), (True, ["@vali_v"]))
        self.assertFalse(self.post("testers", {"scope": "instagram", "who": "vali_v"}).json()["added"])
        self.assertEqual(self.post("testers", {"scope": "instagram", "who": "no spaces"}).status_code, 400)
        self.assertEqual(self.post("testers", {"scope": "whatsapp", "who": "x"}).status_code, 409)
        tid = r["testing"]["testers"][0]["id"]
        self.assertEqual(self.post(f"testers/{tid}/remove", {}).json()["testing"]["testers"], [])

        self.assertEqual(self.post("reply-delay", {"seconds": 10}).json()["testing"]["wait"], {"seconds": 10, "from": "page"})
        self.assertEqual(self.post("reply-delay", {"seconds": 0}).status_code, 400)

    def test_staff_only(self) -> None:
        self.assertEqual(Client().post("/api/seller/ai", {}, content_type="application/json").status_code, 401)

    def test_test_mode_is_each_channels_own(self) -> None:
        self.post("ai", {"channel": "ig", "on": True})
        self.post("ai", {"channel": "tga", "on": True})
        r = self.post("testing", {"on": True, "channel": "ig"}).json()
        self.assertEqual(r["testing"]["channels"], {"ig": True, "tga": False})
        self.assertEqual((r["ai"]["ig"]["off"], r["ai"]["tga"]["off"]), (True, False))      # Telegram goes on
        tg = Contact.objects.create(igsid="tga:9", channel="tga")
        answered = seller.answers()
        self.assertEqual((answered(self.c), answered(tg)), (False, True))
        self.post("testers", {"scope": "instagram", "who": "@ALI"})
        self.assertTrue(seller.answers()(self.c))
        self.assertEqual(self.post("ai", {"channel": "ig", "on": True}).json()["code"], "seller.testing")
        self.assertEqual(self.post("ai", {"channel": "tga", "on": False}).status_code, 200)
        r = self.post("testing", {"on": False, "channel": "ig"}).json()
        self.assertFalse(r["testing"]["on"])
        self.assertFalse(seller.answers()(self.c))                  # off after the test, until switched on
