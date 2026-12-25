import hashlib
import hmac
import json
from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from marketing.meta_app import store
from marketing.models import AppKey

from .models import Contact, Message, WebhookEvent
from .services import purge_contact

SECRET = "test-app-secret"
VERIFY = "test-verify-token"
BUSINESS_ID = "17841400000000001"
USER_ID = "1234567890123456"


def sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class AppKeys:
    """The Meta app's keys as entered on Marketing → Connections → Meta app (sealed in the database, not in .env)."""

    def setUp(self):
        super().setUp()
        store({"META_APP_SECRET": SECRET, "META_VERIFY_TOKEN": VERIFY})


def messaging_payload(*items):
    return {"object": "instagram", "entry": [{"id": BUSINESS_ID, "time": 1765800000000, "messaging": list(items)}]}


def inbound(mid="m_1", text="Salom, maslahat kerak", ts=1765800000000, **message_extra):
    message = {"mid": mid, "text": text, **message_extra}
    return {"sender": {"id": USER_ID}, "recipient": {"id": BUSINESS_ID}, "timestamp": ts, "message": message}


class WebhookTests(AppKeys, TestCase):
    url = reverse("instagram:webhook")

    def post(self, payload, signature=None, raw=None):
        body = raw if raw is not None else json.dumps(payload).encode()
        headers = {}
        if signature is not False:
            headers["HTTP_X_HUB_SIGNATURE_256"] = signature or sign(body)
        return self.client.post(self.url, data=body, content_type="application/json", **headers)

    # --- GET: obunani tasdiqlash ---

    def test_verify_ok_returns_challenge(self):
        r = self.client.get(self.url, {"hub.mode": "subscribe", "hub.verify_token": VERIFY, "hub.challenge": "12345"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b"12345")
        self.assertEqual(r["Content-Type"], "text/plain")

    def test_verify_wrong_token(self):
        r = self.client.get(self.url, {"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "1"})
        self.assertEqual(r.status_code, 403)

    def test_verify_rejected_when_token_not_configured(self):
        AppKey.objects.filter(name="META_VERIFY_TOKEN").delete()
        r = self.client.get(self.url, {"hub.mode": "subscribe", "hub.verify_token": "", "hub.challenge": "1"})
        self.assertEqual(r.status_code, 403)

    # --- POST: imzo ---

    def test_post_without_signature_rejected(self):
        r = self.post(messaging_payload(inbound()), signature=False)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(WebhookEvent.objects.count(), 0)

    def test_post_with_wrong_signature_rejected(self):
        r = self.post(messaging_payload(inbound()), signature=sign(b"other", "other-secret"))
        self.assertEqual(r.status_code, 403)
        self.assertEqual(WebhookEvent.objects.count(), 0)

    def test_post_rejected_when_secret_not_configured(self):
        AppKey.objects.filter(name="META_APP_SECRET").delete()
        r = self.post(messaging_payload(inbound()), signature="sha256=00")
        self.assertEqual(r.status_code, 503)
        self.assertEqual(WebhookEvent.objects.count(), 0)

    def test_invalid_json_with_valid_signature(self):
        r = self.post(None, raw=b"{not json")
        self.assertEqual(r.status_code, 400)

    def test_non_object_json_rejected(self):
        r = self.post(None, raw=b"[1,2,3]")
        self.assertEqual(r.status_code, 400)

    # --- POST: xabarlarni saqlash ---

    def test_inbound_message_saved(self):
        r = self.post(messaging_payload(inbound()))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b"EVENT_RECEIVED")

        contact = Contact.objects.get(igsid=USER_ID)
        msg = Message.objects.get()
        self.assertEqual(msg.contact, contact)
        self.assertEqual(msg.direction, Message.Direction.INBOUND)
        self.assertEqual(msg.text, "Salom, maslahat kerak")
        self.assertEqual(msg.account_id, BUSINESS_ID)
        self.assertEqual(contact.status, Contact.Status.NEW)
        self.assertEqual(contact.last_message_at, msg.sent_at)
        self.assertEqual(contact.last_inbound_at, msg.sent_at)
        self.assertEqual(WebhookEvent.objects.get().status, WebhookEvent.Status.PROCESSED)

    def test_duplicate_delivery_is_idempotent(self):
        payload = messaging_payload(inbound(mid="m_dup"))
        self.post(payload)
        self.post(payload)
        self.assertEqual(Message.objects.count(), 1)
        self.assertEqual(WebhookEvent.objects.count(), 2)

    def test_echo_is_outbound_and_linked_to_recipient(self):
        echo = {
            "sender": {"id": BUSINESS_ID},
            "recipient": {"id": USER_ID},
            "timestamp": 1765800005000,
            "message": {"mid": "m_echo", "text": "Assalomu alaykum!", "is_echo": True},
        }
        self.post(messaging_payload(inbound(), echo))
        out = Message.objects.get(mid="m_echo")
        self.assertEqual(out.direction, Message.Direction.OUTBOUND)
        self.assertEqual(out.contact.igsid, USER_ID)
        contact = Contact.objects.get(igsid=USER_ID)
        self.assertEqual(contact.last_message_at, out.sent_at)
        self.assertLess(contact.last_inbound_at, out.sent_at)

    def test_attachment_message(self):
        attachments = [{"type": "image", "payload": {"url": "https://example.com/a.jpg"}}]
        self.post(messaging_payload(inbound(mid="m_img", text=None, attachments=attachments)))
        msg = Message.objects.get(mid="m_img")
        self.assertEqual(msg.text, "")
        self.assertEqual(msg.attachments, attachments)

    def test_ad_referral_in_message_sets_source(self):
        referral = {"ref": "x", "ad_id": "120200000000001", "source": "ADS", "type": "OPEN_THREAD"}
        self.post(messaging_payload(inbound(referral=referral)))
        msg = Message.objects.get()
        self.assertEqual(msg.ad_id, "120200000000001")
        contact = Contact.objects.get()
        self.assertEqual(contact.source_ad_id, "120200000000001")
        self.assertEqual(contact.source_referral, referral)

    def test_first_ad_source_is_not_overwritten(self):
        self.post(messaging_payload(inbound(mid="a", referral={"ad_id": "first", "source": "ADS"})))
        self.post(messaging_payload(inbound(mid="b", ts=1765800009000, referral={"ad_id": "second", "source": "ADS"})))
        self.assertEqual(Contact.objects.get().source_ad_id, "first")

    def test_referral_only_event_creates_contact(self):
        item = {
            "sender": {"id": USER_ID},
            "recipient": {"id": BUSINESS_ID},
            "timestamp": 1765800000000,
            "referral": {"ad_id": "120200000000002", "source": "ADS", "type": "OPEN_THREAD"},
        }
        self.post(messaging_payload(item))
        self.assertEqual(Message.objects.count(), 0)
        self.assertEqual(Contact.objects.get().source_ad_id, "120200000000002")

    def test_unsend_wipes_message_content(self):
        self.post(messaging_payload(inbound(mid="m_del", text="maxfiy matn")))
        deleted = {
            "sender": {"id": USER_ID},
            "recipient": {"id": BUSINESS_ID},
            "timestamp": 1765800010000,
            "message": {"mid": "m_del", "is_deleted": True},
        }
        self.post(messaging_payload(deleted))
        msg = Message.objects.get(mid="m_del")
        self.assertTrue(msg.is_deleted)
        self.assertEqual(msg.text, "")
        self.assertEqual(msg.raw, {})

    def test_unknown_event_types_are_stored_without_error(self):
        read = {"sender": {"id": USER_ID}, "recipient": {"id": BUSINESS_ID}, "timestamp": 1, "read": {"mid": "m_1"}}
        changes = {"object": "instagram", "entry": [{"id": BUSINESS_ID, "changes": [{"field": "comments", "value": {}}]}]}
        self.assertEqual(self.post(messaging_payload(read)).status_code, 200)
        self.assertEqual(self.post(changes).status_code, 200)
        self.assertEqual(Message.objects.count(), 0)
        self.assertEqual(
            WebhookEvent.objects.filter(status=WebhookEvent.Status.PROCESSED).count(), 2
        )

    def test_malformed_entries_do_not_crash(self):
        payload = {"object": "instagram", "entry": ["x", {"id": 1, "messaging": ["y", {"message": {"text": "no ids"}}]}]}
        self.assertEqual(self.post(payload).status_code, 200)
        self.assertEqual(Message.objects.count(), 0)


class DataDeletionTests(TestCase):
    def test_purge_contact_removes_messages_and_events(self):
        other = Contact.objects.create(igsid="999")
        contact = Contact.objects.create(igsid=USER_ID)
        event = WebhookEvent.objects.create(object_type="instagram", payload=messaging_payload(inbound()))
        unrelated = WebhookEvent.objects.create(object_type="instagram", payload={"entry": [{"id": "999"}]})
        Message.objects.create(contact=contact, mid="m1", direction="in", text="a", sent_at=timezone.now(), event=event)
        Message.objects.create(contact=other, mid="m2", direction="in", text="b", sent_at=timezone.now())

        result = purge_contact(contact)

        self.assertEqual(result, {"messages": 1, "events": 1})
        self.assertFalse(Contact.objects.filter(igsid=USER_ID).exists())
        self.assertFalse(Message.objects.filter(mid="m1").exists())
        self.assertFalse(WebhookEvent.objects.filter(pk=event.pk).exists())
        self.assertTrue(WebhookEvent.objects.filter(pk=unrelated.pk).exists())
        self.assertTrue(Message.objects.filter(mid="m2").exists())

    def test_purge_old_events_command_keeps_messages(self):
        contact = Contact.objects.create(igsid=USER_ID)
        old = WebhookEvent.objects.create(object_type="instagram", payload={})
        WebhookEvent.objects.filter(pk=old.pk).update(received_at=timezone.now() - timedelta(days=40))
        fresh = WebhookEvent.objects.create(object_type="instagram", payload={})
        msg = Message.objects.create(contact=contact, mid="m1", direction="in", sent_at=timezone.now(), event=old)

        out = StringIO()
        call_command("purge_webhook_events", "--days", "30", stdout=out)

        self.assertFalse(WebhookEvent.objects.filter(pk=old.pk).exists())
        self.assertTrue(WebhookEvent.objects.filter(pk=fresh.pk).exists())
        msg.refresh_from_db()
        self.assertIsNone(msg.event)
        self.assertIn("1 ta", out.getvalue())


class AdminSmokeTests(AppKeys, TestCase):
    def setUp(self):
        super().setUp()
        self.admin = get_user_model().objects.create_superuser("boss", "boss@example.com", "x-strong-pass-123")
        self.client.force_login(self.admin)
        body = json.dumps(messaging_payload(inbound(referral={"ad_id": "ad1", "source": "ADS"}))).encode()
        self.client.post(
            reverse("instagram:webhook"), data=body, content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=sign(body),
        )

    def test_admin_pages_render(self):
        contact = Contact.objects.get()
        msg = Message.objects.get()
        event = WebhookEvent.objects.get()
        urls = [
            reverse("admin:index"),
            reverse("admin:instagram_contact_changelist"),
            reverse("admin:instagram_contact_changelist") + "?from_ad=yes",
            reverse("admin:instagram_contact_change", args=[contact.pk]),
            reverse("admin:instagram_message_changelist"),
            reverse("admin:instagram_message_change", args=[msg.pk]),
            reverse("admin:instagram_webhookevent_changelist"),
            reverse("admin:instagram_webhookevent_change", args=[event.pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_purge_action(self):
        contact = Contact.objects.get()
        r = self.client.post(
            reverse("admin:instagram_contact_changelist"),
            {"action": "purge_selected", "_selected_action": [contact.pk]},
            follow=True,
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Contact.objects.count(), 0)
        self.assertEqual(Message.objects.count(), 0)
        self.assertEqual(WebhookEvent.objects.count(), 0)

    def test_reprocess_action(self):
        event = WebhookEvent.objects.get()
        Message.objects.all().delete()
        r = self.client.post(
            reverse("admin:instagram_webhookevent_changelist"),
            {"action": "reprocess_selected", "_selected_action": [event.pk]},
            follow=True,
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Message.objects.count(), 1)


class HealthTests(TestCase):
    def test_health(self):
        r = self.client.get("/api/health/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"status": "ok"})
