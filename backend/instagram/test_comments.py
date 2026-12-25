"""Comments under posts are neither kept nor shown (the owner, 2026-12-26): what Meta sends of them is dropped before
anything is written — no raw event, no message, no contact — while a Direct message in the same request is kept."""

import json
from typing import Any, Dict

from django.test import TestCase
from django.urls import reverse

from marketing.meta_app import store
from marketing.tests import ORIENT, keep_brand

from .models import Contact, Message, WebhookEvent
from .services import process_event, without_comments
from .tests import SECRET, VERIFY, sign

ACCOUNT = ORIENT["ig_user_id"]


def comment(cid: str = "c1", text: str = "Narxi qancha?") -> Dict[str, Any]:
    return {"field": "comments", "value": {"from": {"id": "777", "username": "ali"}, "id": cid, "text": text,
                                           "media": {"id": "1799000111", "media_product_type": "FEED"}}}


def direct(mid: str = "m1", text: str = "Salom") -> Dict[str, Any]:
    return {"sender": {"id": "555"}, "recipient": {"id": ACCOUNT}, "timestamp": 1797400000000,
            "message": {"mid": mid, "text": text}}


class NoCommentsTests(TestCase):
    def setUp(self) -> None:
        keep_brand("orient")
        store({"META_APP_SECRET": SECRET, "META_VERIFY_TOKEN": VERIFY})

    def post(self, payload: Dict[str, Any]):
        body = json.dumps(payload).encode()
        return self.client.post(reverse("instagram:webhook"), data=body, content_type="application/json",
                                HTTP_X_HUB_SIGNATURE_256=sign(body))

    def test_a_comment_alone_leaves_nothing_behind(self) -> None:
        r = self.post({"object": "instagram", "entry": [{"id": ACCOUNT, "time": 1, "changes": [comment()]}]})
        self.assertEqual((r.status_code, r.content), (200, b"EVENT_RECEIVED"))          # Meta is answered all the same
        self.assertEqual((WebhookEvent.objects.count(), Message.objects.count(), Contact.objects.count()), (0, 0, 0))

    def test_a_direct_message_beside_a_comment_is_kept_without_it(self) -> None:
        self.post({"object": "instagram", "entry": [{"id": ACCOUNT, "time": 1, "changes": [comment()],
                                                      "messaging": [direct()]}]})
        self.assertEqual([m.kind for m in Message.objects.all()], ["dm"])
        kept = WebhookEvent.objects.get().payload
        self.assertNotIn("Narxi qancha?", json.dumps(kept, ensure_ascii=False))
        self.assertNotIn("changes", kept["entry"][0])

    def test_a_lead_form_entry_beside_a_comment_stays(self) -> None:
        payload = {"object": "page", "entry": [{"id": "1001001", "changes": [
            comment(), {"field": "leadgen", "value": {"leadgen_id": "9", "page_id": "1001001"}}]}]}
        self.assertEqual([c["field"] for c in without_comments(payload)["entry"][0]["changes"]], ["leadgen"])

    def test_an_event_kept_before_the_rule_is_not_made_into_messages(self) -> None:
        old = WebhookEvent.objects.create(payload={"object": "instagram", "entry": [
            {"id": ACCOUNT, "time": 1, "changes": [comment()]}]})
        self.assertTrue(process_event(old))
        self.assertEqual((Message.objects.count(), Contact.objects.count()), (0, 0))
