"""Comments under posts (services._handle_comment): kept in the customer's conversation as «comment», the business's
public reply as «comment_reply»; the page tags each line #Direct or #Comment and opens the post a comment is under."""

from datetime import timedelta
from typing import Any, Dict, List
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone

from marketing import graph
from marketing.meta_app import store
from marketing.tests import ORIENT, keep_brand

from . import ig_ai
from .models import Contact, Message, SellerState, WebhookEvent
from .services import process_event

ACCOUNT = ORIENT["ig_user_id"]


def comment(cid: str, who: Dict[str, str], text: str, parent: str = "", at: int = 1797400000) -> WebhookEvent:
    value: Dict[str, Any] = {"from": who, "media": {"id": "1799000111", "media_product_type": "FEED"}, "id": cid,
                             "text": text}
    if parent:
        value["parent_id"] = parent
    return WebhookEvent.objects.create(payload={"object": "instagram", "entry": [
        {"id": ACCOUNT, "time": at, "changes": [{"field": "comments", "value": value}]}]})


class CommentTests(TestCase):
    def setUp(self) -> None:
        keep_brand("orient")
        store({"META_APP_SECRET": "app-secret", "META_VERIFY_TOKEN": "verify"})
        self.client = Client()
        self.client.force_login(get_user_model().objects.create_user("owner", is_staff=True))

    def test_a_comment_joins_the_customers_conversation(self) -> None:
        dm_at = timezone.now()
        c = Contact.objects.create(igsid="555", username="ali", last_message_at=dm_at, last_inbound_at=dm_at)
        Message.objects.create(contact=c, account_id=ACCOUNT, mid="m1", direction="in", text="Salom", sent_at=dm_at)
        self.assertTrue(process_event(comment("1786001", {"id": "555", "username": "ali"}, "Narxi qancha?",
                                              at=int(dm_at.timestamp()) + 60)))
        process_event(comment("1786001", {"id": "555", "username": "ali"}, "Narxi qancha?"))       # Meta again
        m = Message.objects.get(mid="c:1786001")
        self.assertEqual((m.contact_id, m.kind, m.direction, m.text), (c.pk, "comment", "in", "Narxi qancha?"))
        self.assertEqual(int(m.sent_at.timestamp()), int(dm_at.timestamp()) + 60)
        c.refresh_from_db()
        self.assertEqual(c.last_inbound_at, dm_at)                   # a comment does not open Direct's window

        conv = self.client.get(f"/api/seller/conversations/{c.pk}").json()
        self.assertEqual([(x["kind"], x["text"]) for x in conv["messages"]], [("dm", "Salom"), ("comment", "Narxi qancha?")])
        item = self.client.get("/api/seller/conversations").json()["items"][0]
        self.assertEqual((item["last_kind"], item["last_text"]), ("comment", "Narxi qancha?"))

    def test_a_new_commenter_and_the_business_reply(self) -> None:
        process_event(comment("1786002", {"id": "901", "username": "vali_v"}, "Manzil?"))
        c = Contact.objects.get(igsid="901")
        self.assertEqual(c.username, "vali_v")
        process_event(comment("1786003", {"id": ACCOUNT, "username": "orient"}, "Direct'ga yozing", parent="1786002"))
        reply = Message.objects.get(mid="c:1786003")
        self.assertEqual((reply.contact_id, reply.kind, reply.direction, reply.reply_to_mid),
                         (c.pk, "comment_reply", "out", "c:1786002"))
        process_event(comment("1786004", {"id": ACCOUNT, "username": "orient"}, "Rahmat", parent="999"))   # unknown
        self.assertFalse(Message.objects.filter(mid="c:1786004").exists())

    def test_a_commenter_known_by_username(self) -> None:
        c = Contact.objects.create(igsid="555", username="Ali")
        process_event(comment("1786005", {"id": "other-id", "username": "ali"}, "Zo'r"))
        self.assertEqual(Message.objects.get(mid="c:1786005").contact_id, c.pk)

    def test_the_ai_answers_direct_only(self) -> None:
        now = timezone.now() - timedelta(seconds=30)
        c = Contact.objects.create(igsid="555", username="ali", last_message_at=now, last_inbound_at=now)
        dm = Message.objects.create(contact=c, account_id=ACCOUNT, mid="m1", direction="in", text="Salom", sent_at=now)
        process_event(comment("1786006", {"id": "555", "username": "ali"}, "Izoh", at=int(now.timestamp()) + 5))
        SellerState.objects.create(pk=1, ig_on=True)
        got = [ig_ai.ig_take({"contact": pk})["item"] for pk in ig_ai.ig_next({})["due"]]                             # the comment after it does not stop it
        self.assertEqual([(i["message"], [m["text"] for m in i["messages"]]) for i in got], [(dm.pk, ["Salom"])])

    def test_the_post_of_a_comment(self) -> None:
        process_event(comment("1786007", {"id": "901", "username": "vali_v"}, "Manzil?"))
        m = Message.objects.get(mid="c:1786007")
        asked: List[Dict[str, Any]] = []

        def meta(method, path, token, env, **p):
            asked.append({"path": path, **p})
            return {"permalink": "https://www.instagram.com/p/ABC123/", "id": path}

        with mock.patch.object(graph, "call", meta):
            r = self.client.get(f"/api/seller/post/{m.pk}")
            self.assertEqual((r.status_code, r["Location"]), (302, "https://www.instagram.com/p/ABC123/"))
            self.client.get(f"/api/seller/post/{m.pk}")
        self.assertEqual(asked, [{"path": "1799000111", "fields": "permalink"}])     # asked once, then kept
        dm = Message.objects.create(contact=m.contact, mid="m9", direction="in", text="x", sent_at=timezone.now())
        self.assertEqual(self.client.get(f"/api/seller/post/{dm.pk}").status_code, 404)
        self.assertIn(Client().get(f"/api/seller/post/{m.pk}").status_code, (401, 403))
