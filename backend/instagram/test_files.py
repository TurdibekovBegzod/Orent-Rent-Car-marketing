"""Files in Direct (files.py): what is sent goes through a fake Meta by an address Meta can fetch; what Instagram
does not name is learnt from its link; the page shows each kind."""

from typing import Any, Dict, List
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone

from marketing import graph
from marketing.graph import MetaError
from marketing.meta_app import store
from marketing.tests import ORIENT, PAGE_TOKEN, keep_brand

from . import files
from .models import Contact, Message, OutFile, SellerState

JPEG = b"\xff\xd8\xff\xe0" + b"\0" * 100
PDF = b"%PDF-1.7\n" + b"\0" * 100
M4A = b"\0\0\0\x20ftypM4A " + b"\0" * 100
MP4 = b"\0\0\0\x20ftypisom" + b"\0" * 100
WAV = b"RIFF\0\0\0\0WAVEfmt " + b"\0" * 100


class SniffTests(TestCase):
    def test_what_a_file_is_comes_from_its_bytes(self) -> None:
        self.assertEqual(files.sniff(JPEG, "x.png"), ("image", "image/jpeg"))
        self.assertEqual(files.sniff(PDF, "shartnoma.pdf"), ("file", "application/pdf"))
        self.assertEqual(files.sniff(M4A), ("audio", "audio/mp4"))
        self.assertEqual(files.sniff(MP4, "a.mp4"), ("video", "video/mp4"))
        self.assertEqual(files.sniff(MP4, "a.mp4", "audio/mp4"), ("audio", "audio/mp4"))
        self.assertEqual(files.sniff(WAV, "ovoz.wav"), ("audio", "audio/wav"))
        self.assertIsNone(files.sniff(b"<html><script>alert(1)</script>", "x.pdf", "application/pdf"))
        self.assertIsNone(files.sniff(b"PK\x03\x04 a docx", "x.docx"))


class FileTests(TestCase):
    def setUp(self) -> None:
        keep_brand("orient")
        store({"META_APP_SECRET": "app-secret", "META_VERIFY_TOKEN": "verify"})
        self.client = Client()
        self.client.force_login(get_user_model().objects.create_user("owner", is_staff=True))
        now = timezone.now()
        self.c = Contact.objects.create(igsid="555", username="ali", last_message_at=now, last_inbound_at=now)
        Message.objects.create(contact=self.c, account_id=ORIENT["ig_user_id"], mid="m1", direction="in", text="Salom",
                               sent_at=now)
        self.calls: List[Dict[str, Any]] = []

    def meta(self, method, path, token, env, **p):
        self.calls.append({"method": method, "path": path, **p})
        if method == "GET":
            return {"access_token": PAGE_TOKEN}
        return {"recipient_id": "555", "message_id": f"out-file-{len(self.calls)}"}

    def upload(self, data: bytes, name: str, kind: str = "", path: str = "file"):
        with mock.patch.object(graph, "call", self.meta):
            return self.client.post(f"/api/seller/conversations/{self.c.pk}/{path}?name={name}&type={kind}", data,
                                    content_type="application/octet-stream")

    def test_a_pdf_goes_by_an_address_meta_can_fetch(self) -> None:
        r = self.upload(PDF, "shartnoma.pdf", "application/pdf").json()
        self.assertEqual(r, {"ok": True})
        sent = self.calls[-1]
        self.assertEqual(sent["message"]["attachment"]["type"], "file")
        url = sent["message"]["attachment"]["payload"]["url"]
        self.assertTrue(url.startswith("https://") and "/api/seller/out/" in url)
        f = OutFile.objects.get()
        self.assertEqual((f.name, f.mime, f.size), ("shartnoma.pdf", "application/pdf", len(PDF)))

        got = Client().get(f"/api/seller/out/{f.token}")             # Meta has no sign-in
        self.assertEqual((got.status_code, got["Content-Type"], bytes(got.content)), (200, "application/pdf", PDF))
        self.assertEqual(Client().get("/api/seller/out/" + "x" * 43).status_code, 404)

        conv = self.client.get(f"/api/seller/conversations/{self.c.pk}").json()
        last = conv["messages"][-1]
        self.assertEqual((last["author"], last["staff"], last["media"]), ("staff", "owner", [{"kind": "file", "name": "shartnoma.pdf"}]))
        item = self.client.get("/api/seller/conversations").json()["items"][0]
        self.assertEqual(item["last_text"], "📎 Fayl")

    def test_a_picture_and_an_audio(self) -> None:
        self.assertEqual(self.upload(JPEG, "", path="picture").json(), {"ok": True})
        self.assertEqual(self.calls[-1]["message"]["attachment"]["type"], "image")
        self.assertEqual(self.upload(WAV, "ovozli-xabar.wav", "audio/wav").json(), {"ok": True})
        self.assertEqual(self.calls[-1]["message"]["attachment"]["type"], "audio")
        kinds = [m["media"][0]["kind"] for m in self.client.get(f"/api/seller/conversations/{self.c.pk}").json()["messages"][1:]]
        self.assertEqual(kinds, ["photo", "audio"])

    def test_what_is_not_taken(self) -> None:
        self.assertEqual(self.upload(b"<html></html>", "x.pdf").json()["code"], "file_type")
        self.assertEqual(self.upload(b"", "x.pdf").json()["code"], "empty")
        big = JPEG + b"\0" * (files.MAX_PICTURE + 1)
        self.assertEqual(self.upload(big, "big.jpg").json()["code"], "file_big")
        Contact.objects.filter(pk=self.c.pk).update(last_inbound_at=timezone.now() - timezone.timedelta(days=2))
        self.assertEqual(self.upload(PDF, "x.pdf").json()["code"], "ig_window")
        self.assertEqual(self.calls, [])
        self.assertFalse(OutFile.objects.exists())

    def test_a_refusal_keeps_nothing(self) -> None:
        with mock.patch.object(graph, "call", side_effect=MetaError("(#100) Unsupported attachment")):
            r = self.client.post(f"/api/seller/conversations/{self.c.pk}/file?name=a.pdf", PDF,
                                 content_type="application/octet-stream").json()
        self.assertEqual((r["code"], r["detail"]), ("ig_refused", "(#100) Unsupported attachment"))
        self.assertFalse(OutFile.objects.exists())
        self.assertEqual(Message.objects.filter(direction="out").count(), 0)

    def test_staff_only(self) -> None:
        r = Client().post(f"/api/seller/conversations/{self.c.pk}/file?name=a.pdf", PDF,
                          content_type="application/octet-stream")
        self.assertIn(r.status_code, (401, 403))

    def test_a_forwarded_video_is_shown_as_a_video(self) -> None:
        m = Message.objects.create(contact=self.c, account_id=ORIENT["ig_user_id"], mid="m2", direction="in", text="",
                                   sent_at=timezone.now(), attachments=[
                                       {"type": "unsupported_type", "payload": {"url": "https://lookaside.example/v"}}])
        line = lambda: self.client.get(f"/api/seller/conversations/{self.c.pk}").json()["messages"][-1]  # noqa: E731
        self.assertEqual(line()["media"], [{"kind": "file", "name": ""}])               # not learnt yet
        self.assertEqual(self.client.get("/api/seller/conversations").json()["items"][0]["last_text"], "📎 Fayl")

        answer = mock.MagicMock()
        answer.__enter__.return_value.read.return_value = b"\0\0\0 ftypisom"
        answer.__enter__.return_value.headers = {"Content-Type": "video/mp4"}
        with mock.patch("urllib.request.urlopen", return_value=answer) as opened:
            files.learn(m.pk)
            files.learn(m.pk)                                                           # learnt once
        self.assertEqual(opened.call_count, 1)
        self.assertEqual(opened.call_args[0][0].headers.get("Range"), "bytes=0-15")
        self.assertEqual(line()["media"], [{"kind": "video", "name": ""}])
        self.assertEqual(self.client.get("/api/seller/conversations").json()["items"][0]["last_text"], "🎥 Video")

    def test_who_the_seller_answers_is_shown(self) -> None:
        item = lambda: self.client.get("/api/seller/conversations").json()["items"][0]  # noqa: E731
        cust = lambda: self.client.get(f"/api/seller/conversations/{self.c.pk}").json()["customer"]  # noqa: E731
        self.assertFalse(item()["ai_on"])
        self.assertEqual((cust()["ai_on"], cust()["ai_test"]), (False, False))
        SellerState.objects.update_or_create(pk=1, defaults={"ig_on": True})
        self.assertTrue(item()["ai_on"])
        SellerState.objects.filter(pk=1).update(ig_on=False, testing=True)
        self.assertFalse(item()["ai_on"])
        self.client.post("/api/seller/testers", {"scope": "instagram", "who": "@ali"}, content_type="application/json")
        self.assertTrue(item()["ai_on"])
        self.assertEqual((cust()["ai_on"], cust()["ai_test"]), (True, True))
